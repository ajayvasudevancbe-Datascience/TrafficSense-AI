"""Dashboard aggregation — every value comes from the actual loaded dataset."""
from __future__ import annotations

import json
from typing import Any

import pandas as pd

from app.models import (
    AgentRun,
    ChatSession,
    Dataset,
    ModelRun,
    PredictionRun,
    ReportRecord,
)
from app.services.congestion_service import classify_volume, compute_thresholds
from app.services.settings_service import get_thresholds
from app.utils.jsonable import jsonable


def dashboard_summary(db, dataset: Dataset, df, mapping: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "dataset": {
            "id": dataset.id,
            "name": dataset.name,
            "source": dataset.source,
            "is_sample": dataset.source == "sample",
            "rows": int(len(df)),
            "uploaded_at": jsonable(dataset.uploaded_at),
        }
    }
    volume = pd.to_numeric(df["traffic_volume"], errors="coerce").dropna() if "traffic_volume" in df.columns else pd.Series(dtype=float)
    summary: dict[str, Any] = {
        "total_records": int(len(df)),
        "avg_volume": round(float(volume.mean()), 2) if len(volume) else None,
        "max_volume": round(float(volume.max()), 2) if len(volume) else None,
        "min_volume": round(float(volume.min()), 2) if len(volume) else None,
        "records_with_volume": int(len(volume)),
    }
    if len(volume) and "location" in df.columns:
        frame = df.assign(_v=pd.to_numeric(df["traffic_volume"], errors="coerce")).dropna(subset=["_v", "location"])
        if len(frame):
            means = frame.groupby("location")["_v"].mean().sort_values(ascending=False)
            top = str(means.index[0])
            summary["top_location"] = {"location": top, "mean_volume": round(float(means.iloc[0]), 2)}
    if len(volume):
        low_pct, high_pct = get_thresholds(db)
        thr = compute_thresholds(volume, low_pct, high_pct)
        bands = classify_volume(volume, thr)
        counts = bands.value_counts()
        share_high = round(100.0 * float((bands == "High").mean()), 2)
        summary["congestion"] = {
            "thresholds": thr,
            "distribution": [{"band": b, "count": int(counts.get(b, 0)), "pct": round(100.0 * int(counts.get(b, 0)) / int(len(volume)), 2)} for b in ("Low", "Medium", "High")],
            "status": "High" if share_high >= 25 else ("Medium" if share_high >= 8 else "Low"),
            "high_share_pct": share_high,
        }
    out["summary"] = jsonable(summary)

    trend: list[dict[str, Any]] = []
    if "timestamp" in df.columns and pd.api.types.is_datetime64_any_dtype(df["timestamp"]) and len(volume):
        v = df[["timestamp", "traffic_volume"]].dropna().copy()
        v["traffic_volume"] = pd.to_numeric(v["traffic_volume"], errors="coerce")
        v = v.dropna().sort_values("timestamp")
        if len(v):
            daily = v.groupby(v["timestamp"].dt.date)["traffic_volume"].mean()
            trend = [{"date": str(d), "mean_volume": round(float(x), 2)} for d, x in daily.items()][-60:]
            out["time_range"] = {"start": jsonable(v["timestamp"].min()), "end": jsonable(v["timestamp"].max())}
    out["trend"] = trend

    best_models = []
    runs = db.query(ModelRun).filter(ModelRun.dataset_id == dataset.id, ModelRun.is_best == True).order_by(ModelRun.id.desc()).all()  # noqa: E712
    seen: set[str] = set()
    for r in runs:
        if r.horizon in seen:
            continue
        seen.add(r.horizon)
        best_models.append(
            {"model_run_id": r.id, "horizon": r.horizon, "model_name": r.model_name, "metrics": json.loads(r.metrics_json or "{}"), "created_at": jsonable(r.created_at)}
        )
    out["models"] = best_models

    pred = db.query(PredictionRun).filter(PredictionRun.dataset_id == dataset.id).order_by(PredictionRun.id.desc()).first()
    if pred:
        pts = json.loads(pred.result_json or "[]")
        out["prediction"] = {"id": pred.id, "horizon": pred.horizon, "periods": pred.periods, "first": pts[:6], "created_at": jsonable(pred.created_at)}
    else:
        out["prediction"] = None

    recent = []
    for r in db.query(ReportRecord).filter(ReportRecord.dataset_id == dataset.id).order_by(ReportRecord.id.desc()).limit(3).all():
        recent.append({"kind": r.kind, "label": f"{r.kind.upper()} report", "filename": r.filename, "created_at": jsonable(r.created_at)})
    for a in db.query(AgentRun).filter(AgentRun.dataset_id == dataset.id).order_by(AgentRun.id.desc()).limit(2).all():
        recent.append({"kind": "agent", "label": "AI agent run", "detail": a.request[:80], "created_at": jsonable(a.created_at)})
    for c in db.query(ChatSession).filter(ChatSession.dataset_id == dataset.id).order_by(ChatSession.id.desc()).limit(2).all():
        recent.append({"kind": "chat", "label": "Chat session", "detail": c.title, "created_at": jsonable(c.created_at)})
    recent.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    out["recent_history"] = recent[:6]
    out["map_available"] = bool("latitude" in df.columns and "longitude" in df.columns)
    out["accident_label_available"] = bool(mapping.get("accident_label"))
    return jsonable(out)
