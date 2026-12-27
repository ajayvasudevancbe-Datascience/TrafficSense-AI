"""Bounded AI provider selection, fallback, and secret-free health metrics."""
from __future__ import annotations

import ipaddress
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from app.core.config import settings


class ProviderError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def classify_error(exc: Exception) -> ProviderError:
    text = str(exc).lower()
    if any(word in text for word in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
        return ProviderError("quota", "The AI provider quota or rate limit was reached.")
    if any(word in text for word in ("api key", "api_key", "401", "unauthenticated", "invalid key", "permission_denied", "403")):
        return ProviderError("invalid_key", "The AI provider rejected its configured credentials.")
    if any(word in text for word in ("timeout", "timed out", "connection", "network", "getaddrinfo", "unreachable", "ssl", "urlopen error")):
        return ProviderError("network", "Could not reach the AI provider. Check the server connection and try again.")
    if any(word in text for word in ("500", "502", "503", "504", "internal server error", "temporarily unavailable")):
        return ProviderError("temporary", "The AI provider is temporarily unavailable.")
    return ProviderError("error", "The AI provider could not complete the request.")


def _gemini_call(api_key: str, model: str, prompt: str, image: tuple[bytes, str] | None) -> str:
    try:
        from google import genai
    except Exception as exc:  # noqa: BLE001
        raise ProviderError("error", "The google-genai package is not installed on the backend.") from exc
    try:
        client = genai.Client(api_key=api_key)
        contents: Any = prompt
        if image:
            data, mime_type = image
            contents = [genai.types.Content(role="user", parts=[genai.types.Part.from_text(text=prompt), genai.types.Part.from_bytes(data=data, mime_type=mime_type)])]
        response = client.models.generate_content(model=model, contents=contents)
        answer = getattr(response, "text", None)
        if not answer:
            raise ProviderError("error", "Gemini returned an empty response.")
        return answer.strip()
    except ProviderError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise classify_error(exc) from exc


def _http_json(url: str, payload: dict[str, Any] | None, timeout: float, headers: dict[str, str] | None = None) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            value = json.loads(response.read().decode("utf-8"))
            if not isinstance(value, dict):
                raise ProviderError("error", "The AI provider returned an invalid response.")
            return value
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise ProviderError("quota", "The AI provider quota or rate limit was reached.") from exc
        if exc.code in (401, 403):
            raise ProviderError("invalid_key", "The AI provider rejected its configured credentials.") from exc
        raise classify_error(Exception(f"HTTP {exc.code}")) from exc
    except ProviderError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise classify_error(exc) from exc


def _remote_host_allowed(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        address = ipaddress.ip_address(host)
        return not (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved)
    except ValueError:
        return True


class ProviderManager:
    """Prefer Gemini, then configured remote Ollama, then explicitly enabled paid fallback."""

    def __init__(self, config=settings, gemini_call: Callable[..., str] = _gemini_call, sleep: Callable[[float], None] = time.sleep):
        self.config = config
        self.gemini_call = gemini_call
        self.sleep = sleep
        self._lock = threading.Lock()
        self._calls = 0
        self._errors = 0
        self._attempts = 0
        self._active_provider: str | None = None
        self._last_success: str | None = None
        self._quota_until: dict[int, float] = {}
        self._key_until: dict[int, float] = {}
        self._switches: deque[dict[str, str]] = deque(maxlen=40)

    @property
    def gemini_keys(self) -> list[str]:
        return [key.strip() for key in (self.config.gemini_api_key, self.config.gemini_api_key_2, self.config.gemini_api_key_3) if key and key.strip()]

    @property
    def configured(self) -> bool:
        return bool(self.gemini_keys or (self.config.ollama_model and _remote_host_allowed(self.config.ollama_remote_url)) or self._paid_configured())

    def _paid_configured(self) -> bool:
        return bool(self.config.allow_paid_fallback and self.config.fallback_api_base_url and self.config.fallback_api_key and self.config.fallback_model)

    def _record_success(self, provider: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._calls += 1
            self._last_success = now
            previous = self._active_provider
            if previous and previous != provider:
                self._switches.append({"from": previous, "to": provider, "at": now})
            self._active_provider = provider

    def _record_failure(self) -> None:
        with self._lock:
            self._calls += 1
            self._errors += 1

    def _gemini(self, prompt: str, image: tuple[bytes, str] | None) -> tuple[str, str]:
        keys = self.gemini_keys
        last_error: ProviderError | None = None
        now = time.monotonic()
        for index, key in enumerate(keys):
            with self._lock:
                quota_until = self._quota_until.get(index, 0)
                key_until = self._key_until.get(index, 0)
            if quota_until > now:
                last_error = ProviderError("quota", "The Gemini quota was reached recently; retry is cooling down.")
                continue
            if key_until > now:
                last_error = ProviderError("invalid_key", "A Gemini credential is cooling down after an authentication failure.")
                continue
            for attempt in range(3):
                with self._lock:
                    self._attempts += 1
                try:
                    return "Gemini", self.gemini_call(key, self.config.gemini_model, prompt, image)
                except ProviderError as exc:
                    last_error = exc
                    if exc.code == "quota":
                        with self._lock:
                            self._quota_until[index] = time.monotonic() + 300
                        # Keys from one Google project may share quota. Stop this pool by default.
                        if getattr(self.config, "gemini_keys_independent_quotas", False):
                            break
                        return self._try_remote_fallback(prompt, image, exc)
                    if exc.code == "invalid_key":
                        with self._lock:
                            self._key_until[index] = time.monotonic() + 1800
                        break
                    if exc.code in {"network", "temporary"} and attempt < 2:
                        self.sleep(0.25 * (2**attempt))
                        continue
                    break
            else:
                continue
        return self._try_remote_fallback(prompt, image, last_error)

    def _try_remote_fallback(self, prompt: str, image: tuple[bytes, str] | None, previous: ProviderError | None) -> tuple[str, str]:
        if self.config.ollama_remote_url and self.config.ollama_model:
            try:
                with self._lock:
                    self._attempts += 1
                answer = self._ollama(prompt, image)
                return "Remote Ollama", answer
            except ProviderError:
                pass
        if self._paid_configured():
            try:
                with self._lock:
                    self._attempts += 1
                answer = self._compatible_provider(prompt, image)
                return "Configured cloud fallback", answer
            except ProviderError:
                pass
        if previous:
            raise previous
        raise ProviderError("not_configured", "No AI provider is configured. Configure Gemini or a remote fallback provider.")

    def _ollama(self, prompt: str, image: tuple[bytes, str] | None) -> str:
        base_url = self.config.ollama_remote_url.rstrip("/")
        if not _remote_host_allowed(base_url):
            raise ProviderError("unavailable", "Ollama must use a hosted HTTPS endpoint; localhost is not supported for deployment.")
        try:
            models = _http_json(f"{base_url}/api/tags", None, 1.5).get("models", [])
            available = {str(item.get("name", "")) for item in models if isinstance(item, dict)}
            if self.config.ollama_model not in available:
                raise ProviderError("unavailable", "The configured remote Ollama model is not available.")
            body: dict[str, Any] = {"model": self.config.ollama_model, "stream": False, "messages": [{"role": "user", "content": prompt}]}
            if image:
                import base64

                body["messages"][0]["images"] = [base64.b64encode(image[0]).decode("ascii")]
            response = _http_json(f"{base_url}/api/chat", body, 15)
            answer = (response.get("message") or {}).get("content")
            if not answer:
                raise ProviderError("error", "Remote Ollama returned an empty response.")
            return str(answer).strip()
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise classify_error(exc) from exc

    def _compatible_provider(self, prompt: str, image: tuple[bytes, str] | None) -> str:
        import base64

        url = self.config.fallback_api_base_url.rstrip("/") + "/chat/completions"
        content: Any = prompt
        if image:
            data = base64.b64encode(image[0]).decode("ascii")
            content = [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": f"data:{image[1]};base64,{data}"}}]
        body = {"model": self.config.fallback_model, "messages": [{"role": "user", "content": content}], "stream": False}
        response = _http_json(url, body, 20, {"Authorization": f"Bearer {self.config.fallback_api_key}"})
        answer = ((response.get("choices") or [{}])[0].get("message") or {}).get("content")
        if not answer:
            raise ProviderError("error", "The configured cloud fallback returned an empty response.")
        return str(answer).strip()

    def generate(self, prompt: str, image: tuple[bytes, str] | None = None) -> str:
        try:
            provider, answer = self._gemini(prompt, image)
            self._record_success(provider)
            return answer
        except ProviderError:
            self._record_failure()
            raise

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active_provider": self._active_provider,
                "model": self.config.gemini_model if self._active_provider in (None, "Gemini") else self.config.ollama_model if self._active_provider == "Remote Ollama" else self.config.fallback_model,
                "configured": self.configured,
                "gemini_key_slots_configured": len(self.gemini_keys),
                "remote_ollama_configured": bool(self.config.ollama_remote_url and self.config.ollama_model),
                "paid_fallback_enabled": self._paid_configured(),
                "request_count": self._calls,
                "error_count": self._errors,
                "provider_attempt_count": self._attempts,
                "last_success": self._last_success,
                "provider_switches": list(self._switches),
                "quota_information": "Not provided by the configured provider API.",
            }


provider_manager = ProviderManager()
