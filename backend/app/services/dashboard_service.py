"""Dashboard aggregation — every value comes from the actual loaded dataset."""
from __future__ import annotations

import json
from typing import Any

import pandas as pd

from app.models import (
    ActivityLog,
    AgentRun,
    ChatSession,
    Dataset,
    ModelRun,
    PredictionRun,
    ReportRecord,
)
from app.services.congestion_service import classify_volume, compute_thresholds
from app.api.risk import risk_summary
from app.services.settings_service import get_thresholds
from app.services.map_service import map_view_summary
from app.utils.jsonable import jsonable


def dashboard_summary(db, dataset: Dataset, df, mapping: dict[str, Any], period: str = "daily") -> dict[str, Any]:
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

    out["map_view"] = map_view_summary(df)

    trend: list[dict[str, Any]] = []
    timestamp_available = "timestamp" in df.columns and pd.api.types.is_datetime64_any_dtype(df["timestamp"])
    trend_message = None
    if timestamp_available and len(volume):
        v = df[["timestamp", "traffic_volume"]].dropna().copy()
        v["traffic_volume"] = pd.to_numeric(v["traffic_volume"], errors="coerce")
        v = v.dropna().sort_values("timestamp")
        if len(v):
            frequency = {"daily": "D", "weekly": "W-MON", "monthly": "MS"}.get(period, "D")
            grouped = v.set_index("timestamp")["traffic_volume"].resample(frequency).agg(["mean", "count"]).dropna(subset=["mean"])
            trend = [
                {"date": ts.date().isoformat(), "mean_volume": round(float(row["mean"]), 2), "records": int(row["count"])}
                for ts, row in grouped.iterrows()
            ][-60:]
            out["time_range"] = {"start": jsonable(v["timestamp"].min()), "end": jsonable(v["timestamp"].max())}
    elif not timestamp_available:
        trend_message = "No timestamp column is available in this dataset. Upload a dataset containing a valid date/time column to analyze traffic trends over time."
    elif not trend:
        trend_message = "No rows contain both a valid date/time value and a numeric traffic volume, so a time trend cannot be calculated."
    out["trend"] = trend
    out["trend_period"] = period
    out["trend_available"] = bool(trend)
    out["trend_message"] = trend_message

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

    # The active model is the newest best run with a saved artifact. A later
    # comparison row can be a losing model and must not replace it as active.
    latest_model = (
        db.query(ModelRun)
        .filter(ModelRun.dataset_id == dataset.id, ModelRun.is_baseline == False, ModelRun.is_best == True, ModelRun.artifact_path != "")  # noqa: E712
        .order_by(ModelRun.id.desc())
        .first()
    )
    if latest_model:
        baseline_run = (
            db.query(ModelRun)
            .filter(ModelRun.dataset_id == dataset.id, ModelRun.horizon == latest_model.horizon, ModelRun.is_baseline == True, ModelRun.id < latest_model.id)  # noqa: E712
            .order_by(ModelRun.id.desc())
            .first()
        )
        next_baseline = (
            db.query(ModelRun)
            .filter(ModelRun.dataset_id == dataset.id, ModelRun.horizon == latest_model.horizon, ModelRun.is_baseline == True, ModelRun.id > latest_model.id)  # noqa: E712
            .order_by(ModelRun.id.asc())
            .first()
        )
        batch_query = db.query(ModelRun).filter(ModelRun.dataset_id == dataset.id, ModelRun.horizon == latest_model.horizon)
        if baseline_run:
            batch_query = batch_query.filter(ModelRun.id >= baseline_run.id)
        if next_baseline:
            batch_query = batch_query.filter(ModelRun.id < next_baseline.id)
        batch = batch_query.order_by(ModelRun.id.asc()).all()
        out["latest_model"] = {
            "dataset_name": dataset.name,
            "horizon": latest_model.horizon,
            "model_name": latest_model.model_name,
            "created_at": jsonable(latest_model.created_at),
            "metrics": json.loads(latest_model.metrics_json or "{}"),
            "comparison": [
                {"model_name": run.model_name, "is_baseline": run.is_baseline, "is_best": run.is_best, "metrics": json.loads(run.metrics_json or "{}")}
                for run in batch
            ],
        }
    else:
        out["latest_model"] = None

    pred = db.query(PredictionRun).filter(PredictionRun.dataset_id == dataset.id).order_by(PredictionRun.id.desc()).first()
    if pred:
        pts = json.loads(pred.result_json or "[]")
        model = db.get(ModelRun, pred.model_run_id)
        low_pct, high_pct = get_thresholds(db)
        thresholds = compute_thresholds(volume, low_pct, high_pct) if len(volume) else None
        forecast_points = []
        for point in pts[:6]:
            item = dict(point)
            if thresholds is not None and item.get("predicted_volume") is not None:
                item["congestion"] = str(classify_volume(pd.Series([item["predicted_volume"]]), thresholds).iloc[0])
            forecast_points.append(item)
        out["prediction"] = {
            "id": pred.id,
            "horizon": pred.horizon,
            "periods": pred.periods,
            "first": forecast_points,
            "created_at": jsonable(pred.created_at),
            "model_name": model.model_name if model else None,
            "model_run_id": pred.model_run_id,
        }
    else:
        out["prediction"] = None

    recent = []
    for event in db.query(ActivityLog).filter(ActivityLog.dataset_id == dataset.id).order_by(ActivityLog.id.desc()).limit(12).all():
        recent.append({"kind": event.kind, "label": event.label, "detail": event.detail, "created_at": jsonable(event.created_at)})
    for r in db.query(ReportRecord).filter(ReportRecord.dataset_id == dataset.id).order_by(ReportRecord.id.desc()).limit(3).all():
        if not any(item.get("kind") == "report" and item.get("detail") == r.filename for item in recent):
            recent.append({"kind": "report", "label": f"{r.kind.upper()} report generated", "detail": r.filename, "created_at": jsonable(r.created_at)})
    for a in db.query(AgentRun).filter(AgentRun.dataset_id == dataset.id).order_by(AgentRun.id.desc()).limit(2).all():
        recent.append({"kind": "agent", "label": "AI agent run", "detail": a.request[:80], "created_at": jsonable(a.created_at)})
    for c in db.query(ChatSession).filter(ChatSession.dataset_id == dataset.id).order_by(ChatSession.id.desc()).limit(2).all():
        recent.append({"kind": "chat", "label": "Chat session", "detail": c.title, "created_at": jsonable(c.created_at)})
    recent.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    out["recent_history"] = recent[:6]
    low_pct, high_pct = get_thresholds(db)
    out["risk_intelligence"] = risk_summary(db, dataset, df, mapping)
    out["accident_label_available"] = bool(mapping.get("accident_label"))
    out["column_intelligence"] = {
        "mapping": mapping,
        "timestamp_available": timestamp_available,
        "traffic_volume_available": "traffic_volume" in df.columns and bool(len(volume)),
        "vehicle_type": mapping.get("vehicle_type"),
        "speed": mapping.get("speed"),
        "congestion_level": mapping.get("congestion_level"),
        "accident_label": mapping.get("accident_label"),
        "weather": mapping.get("weather", []),
        "road_or_location": mapping.get("location"),
    }
    return jsonable(out)
