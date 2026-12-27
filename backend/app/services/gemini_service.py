"""Gemini integration: grounded evidence bundle, chatbot calls and error handling.

The API key is read from the backend environment only (GEMINI_API_KEY); it is never
returned by an endpoint, logged or written into a report.
"""
from __future__ import annotations

import json
from typing import Any

from app.core.config import settings
from app.utils.jsonable import jsonable


class GeminiError(Exception):
    """A Gemini problem with a stable code the API can return."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


NOT_CONFIGURED_MESSAGE = (
    "Gemini is not configured. Add GEMINI_API_KEY (and optionally GEMINI_MODEL) to backend/.env and restart the backend."
)


def is_configured() -> bool:
    return bool((settings.gemini_api_key or "").strip())


def _classify_exception(exc: Exception) -> GeminiError:
    text = str(exc).lower()
    if any(k in text for k in ("api key", "api_key", "401", "unauthenticated", "invalid key", "permission_denied", "403")):
        return GeminiError("invalid_key", "The Gemini API key was rejected. Check GEMINI_API_KEY in backend/.env.")
    if any(k in text for k in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
        return GeminiError("quota", "The Gemini API quota for this model was reached. Try again later or set another GEMINI_MODEL in backend/.env.")
    if any(k in text for k in ("timeout", "timed out", "connection", "network", "getaddrinfo", "unreachable", "ssl")):
        return GeminiError("network", "Could not reach the Gemini API (network error). Check your connection and try again.")
    return GeminiError("error", f"Gemini returned an error: {exc}")


def build_evidence(db, dataset_row, df, mapping: dict[str, Any]) -> dict[str, Any]:
    """A compact, real summary of the dataset and its results for grounding answers."""
    import pandas as pd

    from app.models import ModelRun, PredictionRun
    from app.services.congestion_service import congestion_summary
    from app.services.settings_service import get_thresholds
    from app.services.accident_risk_service import accident_risk_analysis

    evidence: dict[str, Any] = {
        "dataset": {
            "id": dataset_row.id,
            "name": dataset_row.name,
            "source": dataset_row.source,
            "is_sample": dataset_row.source == "sample",
            "rows": int(len(df)),
            "columns": list(map(str, df.columns)),
        }
    }
    target = "traffic_volume" if "traffic_volume" in df.columns else None
    if target:
        s = pd.to_numeric(df[target], errors="coerce").dropna()
        evidence["target"] = {
            "column": "traffic_volume",
            "mean": round(float(s.mean()), 2) if len(s) else None,
            "median": round(float(s.median()), 2) if len(s) else None,
            "min": round(float(s.min()), 2) if len(s) else None,
            "max": round(float(s.max()), 2) if len(s) else None,
            "std": round(float(s.std()), 2) if len(s) else None,
        }
    if "timestamp" in df.columns and pd.api.types.is_datetime64_any_dtype(df["timestamp"]):
        ts = df["timestamp"].dropna()
        if len(ts):
            evidence["time_range"] = {"start": jsonable(ts.min()), "end": jsonable(ts.max())}
    if "location" in df.columns and target:
        grp = df.assign(_v=pd.to_numeric(df[target], errors="coerce")).dropna(subset=["_v", "location"]).groupby("location")["_v"]
        means = grp.mean().sort_values(ascending=False)
        evidence["locations"] = {
            "count": int(len(means)),
            "top_by_mean_volume": [{"location": str(k), "mean_volume": round(float(v), 2), "records": int(grp.count().get(k, 0))} for k, v in means.head(8).items()],
            "lowest_by_mean_volume": [{"location": str(k), "mean_volume": round(float(v), 2)} for k, v in means.tail(3).items()],
        }
    if "timestamp" in df.columns and pd.api.types.is_datetime64_any_dtype(df["timestamp"]) and target:
        v = df[["timestamp", target]].dropna().copy()
        v[target] = pd.to_numeric(v[target], errors="coerce")
        v = v.dropna()
        if len(v):
            by_day = v.groupby(v["timestamp"].dt.date)[target].mean()
            if len(by_day):
                evidence["daily"] = {
                    "days": int(len(by_day)),
                    "highest_mean_day": {"date": str(by_day.idxmax()), "mean_volume": round(float(by_day.max()), 2)},
                    "lowest_mean_day": {"date": str(by_day.idxmin()), "mean_volume": round(float(by_day.min()), 2)},
                }
            by_wd = v.groupby(v["timestamp"].dt.day_of_week)[target].mean()
            days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            evidence["weekday_mean_volume"] = {days[int(d)]: round(float(x), 2) for d, x in by_wd.items()}
            by_hour = v.groupby(v["timestamp"].dt.hour)[target].mean()
            evidence["peak_hour"] = {"hour": int(by_hour.idxmax()), "mean_volume": round(float(by_hour.max()), 2)}
    try:
        low_pct, high_pct = get_thresholds(db)
        cong = congestion_summary(df, mapping, low_pct, high_pct)
        evidence["congestion"] = {
            "thresholds": cong.get("thresholds"),
            "distribution": cong.get("distribution"),
            "top_locations": (cong.get("by_location") or [])[:6],
            "latest": cong.get("latest"),
        }
    except Exception:  # noqa: BLE001
        evidence["congestion"] = None
    try:
        evidence["accident_risk"] = accident_risk_analysis(df, mapping).get("status")
    except Exception:  # noqa: BLE001
        evidence["accident_risk"] = None
    runs = db.query(ModelRun).filter(ModelRun.dataset_id == dataset_row.id).order_by(ModelRun.id.desc()).limit(40).all()
    if runs:
        by_horizon: dict[str, list[dict[str, Any]]] = {}
        for r in runs:
            by_horizon.setdefault(r.horizon, []).append(
                {"model": r.model_name, "metrics": json.loads(r.metrics_json or "{}"), "is_best": r.is_best, "is_baseline": r.is_baseline, "created_at": jsonable(r.created_at)}
            )
        evidence["trained_models"] = {h: rows[:6] for h, rows in by_horizon.items()}
    preds = db.query(PredictionRun).filter(PredictionRun.dataset_id == dataset_row.id).order_by(PredictionRun.id.desc()).limit(3).all()
    if preds:
        pmap = []
        for p in preds:
            points = json.loads(p.result_json or "[]")
            pmap.append({"horizon": p.horizon, "periods": p.periods, "created_at": jsonable(p.created_at), "points": points[:12]})
        evidence["recent_forecasts"] = pmap
    return jsonable(evidence)


SYSTEM_PROMPT = (
    "You are the TrafficSense AI assistant, a traffic analytics chatbot embedded in a smart-city dashboard.\n"
    "You are given an EVIDENCE block produced by Python from the currently loaded dataset. Rules:\n"
    "1. Use ONLY numbers that appear in the EVIDENCE block. Never invent, estimate or round a value that is not there.\n"
    "2. If the answer is not in the evidence, say plainly that the dataset does not contain that information.\n"
    "3. For greetings, thanks or general questions (not about traffic data), reply briefly and naturally without inventing data.\n"
    "4. Keep answers concise (2-5 sentences unless asked for detail), mention the dataset name and that sample datasets are synthetic when relevant.\n"
    "5. When the question asks for a prediction and no trained model or forecast exists in the evidence, say that a model must be trained on the Traffic Prediction page first.\n"
    "6. Explain ML model results (MAE, RMSE, R2) in plain words when asked.\n"
)


def _call_gemini(prompt: str) -> str:
    """Send a prompt to Gemini using the unified Google Gen AI SDK."""
    try:
        from google import genai
    except Exception as exc:  # noqa: BLE001
        raise GeminiError("error", "The google-genai package is not installed on the backend.") from exc
    if not is_configured():
        raise GeminiError("not_configured", NOT_CONFIGURED_MESSAGE)
    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(model=settings.gemini_model, contents=prompt)
        text = getattr(response, "text", None)
        if not text:
            raise GeminiError("error", "Gemini returned an empty response.")
        return text.strip()
    except GeminiError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _classify_exception(exc) from exc


def answer_question(question: str, evidence: dict[str, Any], history: list[dict[str, str]] | None = None) -> str:
    """Answer one question grounded in the evidence bundle."""
    parts = [SYSTEM_PROMPT, "\nEVIDENCE (computed from the loaded dataset):\n" + json.dumps(evidence, ensure_ascii=False)]
    if history:
        convo = "\n".join(f"{m['role']}: {m['content']}" for m in history[-6:])
        parts.append("\nCONVERSATION SO FAR:\n" + convo)
    parts.append("\nUSER QUESTION:\n" + question)
    return _call_gemini("\n".join(parts))


def ping() -> dict[str, Any]:
    """Report whether Gemini is configured (no network call)."""
    return {"configured": is_configured(), "model": settings.gemini_model if is_configured() else None}
