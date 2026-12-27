from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.provider_manager import ProviderError, ProviderManager


def config(**updates):
    values = {
        "gemini_api_key": "key-one",
        "gemini_api_key_2": "",
        "gemini_api_key_3": "",
        "gemini_model": "test-model",
        "gemini_keys_independent_quotas": False,
        "ollama_remote_url": "",
        "ollama_model": "",
        "fallback_api_base_url": "",
        "fallback_api_key": "",
        "fallback_model": "",
        "allow_paid_fallback": False,
    }
    values.update(updates)
    return SimpleNamespace(**values)


def test_gemini_tries_backup_after_invalid_primary_key():
    seen = []

    def call(key, model, prompt, image):
        seen.append(key)
        if key == "key-one":
            raise ProviderError("invalid_key", "bad key")
        return "backup answer"

    manager = ProviderManager(config(gemini_api_key_2="key-two"), gemini_call=call, sleep=lambda _: None)
    assert manager.generate("hello") == "backup answer"
    assert seen == ["key-one", "key-two"]
    assert manager.snapshot()["active_provider"] == "Gemini"
    assert manager.snapshot()["gemini_key_slots_configured"] == 2


def test_quota_does_not_retry_same_key_on_every_message():
    attempts = []

    def call(key, model, prompt, image):
        attempts.append(key)
        raise ProviderError("quota", "quota")

    manager = ProviderManager(config(), gemini_call=call, sleep=lambda _: None)
    with pytest.raises(ProviderError, match="quota"):
        manager.generate("first")
    with pytest.raises(ProviderError, match="cooling down"):
        manager.generate("second")
    assert attempts == ["key-one"]
    assert manager.snapshot()["error_count"] == 2


def test_remote_ollama_is_used_when_gemini_quota_is_exhausted(monkeypatch):
    def call(*args):
        raise ProviderError("quota", "quota")

    manager = ProviderManager(config(ollama_remote_url="https://ollama.example", ollama_model="traffic"), gemini_call=call, sleep=lambda _: None)
    monkeypatch.setattr(manager, "_ollama", lambda prompt, image: "remote answer")
    assert manager.generate("question") == "remote answer"
    snapshot = manager.snapshot()
    assert snapshot["active_provider"] == "Remote Ollama"
    assert snapshot["provider_switches"] == []


def test_paid_fallback_needs_explicit_opt_in():
    cfg = config(fallback_api_base_url="https://api.example/v1", fallback_api_key="configured", fallback_model="model")
    manager = ProviderManager(cfg, gemini_call=lambda *args: (_ for _ in ()).throw(ProviderError("quota", "quota")), sleep=lambda _: None)
    assert manager.snapshot()["paid_fallback_enabled"] is False
    with pytest.raises(ProviderError, match="quota"):
        manager.generate("question")


def test_primary_is_tried_again_after_quota_cooldown_expires():
    attempts = []

    def call(key, model, prompt, image):
        attempts.append(key)
        if len(attempts) == 1:
            raise ProviderError("quota", "quota")
        return "primary recovered"

    manager = ProviderManager(config(), gemini_call=call, sleep=lambda _: None)
    with pytest.raises(ProviderError):
        manager.generate("first")
    manager._quota_until.clear()
    assert manager.generate("recovery") == "primary recovered"
    assert attempts == ["key-one", "key-one"]


def test_remote_ollama_rejects_localhost():
    manager = ProviderManager(config(ollama_remote_url="http://127.0.0.1:11434", ollama_model="traffic"))
    with pytest.raises(ProviderError, match="hosted HTTPS"):
        manager._ollama("question", None)
