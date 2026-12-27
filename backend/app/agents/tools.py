"""The six Python tools the LangGraph agent can call. All numbers are computed here, never by the LLM."""
from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool

from app.core.db import SessionLocal
from app.models import Dataset, ModelRun
from app.services import congestion_service, dashboard_service, prediction_service, report_service
from app.services.dataset_service import DatasetError, dataset_frame_and_mapping
from app.services.eda_service import run_eda
from app.services.settings_service import get_thresholds
from app.utils.jsonable import jsonable


def _dumps(payload: Any) -> str:
    return json.dumps(jsonable(payload), ensure_ascii=False, default=str)


def _load(db, dataset_id: int):
    row = db.get(Dataset, dataset_id)
    if row is None:
        raise DatasetError(f"Dataset {dataset_id} was not found.")
    return dataset_frame_and_mapping(db, dataset_id)


@tool
def analyze_dataset(dataset_id: int) -> str:
    """Profile the loaded dataset: rows, columns, missing values, duplicates, outliers, target statistics and top locations. Use this first for any general dataset question."""
    db = SessionLocal()
    try:
        row, df, mapping = _load(db, dataset_id)
        eda = run_eda(df, mapping)
        dash = dashboard_service.dashboard_summary(db, row, df, mapping)
        out = {
            "dataset": dash.get("dataset"),
            "summary": dash.get("summary"),
            "time_range": dash.get("time_range"),
            "columns": eda.get("columns"),
            "numeric_columns": eda.get("numeric_columns"),
            "categorical_columns": eda.get("categorical_columns"),
            "target": eda.get("target"),
            "duplicates": eda.get("duplicates"),
            "missing_columns": {k: v for k, v in eda.get("missing", {}).items() if v["count"] > 0},
            "outliers": eda.get("outliers"),
            "top_correlations": eda.get("correlations", {}).get("top_pairs", [])[:5],
            "time": {k: v for k, v in (eda.get("time") or {}).items() if k in ("has_time", "start", "end", "hourly_profile", "weekday_profile")},
            "top_locations": (dash.get("summary") or {}).get("top_location"),
        }
        return _dumps(out)
    except Exception as exc:  # noqa: BLE001
        return _dumps({"error": str(exc)})
    finally:
        db.close()


@tool
def predict_traffic(dataset_id: int, horizon: str = "hourly") -> str:
    """Train and compare forecasting models (Linear Regression, Random Forest, Gradient Boosting, XGBoost against a naive lag baseline) on a chronological split and return the metrics plus a short future forecast. horizon is hourly, daily or weekly."""
    db = SessionLocal()
    try:
        row, df, mapping = _load(db, dataset_id)
        result = prediction_service.train_models(df, horizon)
        artifacts = result.pop("_artifacts")
        forecast = prediction_service.forecast_from_artifact(artifacts, 12 if horizon == "hourly" else 6)
        out = {
            "dataset": row.name,
            "horizon": horizon,
            "rows": result["rows"],
            "train_rows": result["train_rows"],
            "test_rows": result["test_rows"],
            "baseline": result["baseline"],
            "models": result["results"],
            "best_model": result["best_model"],
            "best_metrics": result["best_metrics"],
            "beats_baseline": result["beats_baseline"],
            "forecast_preview": forecast,
            "note": "Metrics are measured on the chronological holdout split. Forecast values are estimates.",
        }
        return _dumps(out)
    except prediction_service.PredictionError as exc:
        return _dumps({"error": str(exc), "hint": "Try another horizon; check the dataset supports it."})
    except Exception as exc:  # noqa: BLE001
        return _dumps({"error": str(exc)})
    finally:
        db.close()


@tool
def classify_congestion(dataset_id: int) -> str:
    """Classify traffic into Low / Medium / High congestion bands from the dataset's own volume percentiles, with distribution, top congested locations and hourly/weekday patterns."""
    db = SessionLocal()
    try:
        row, df, mapping = _load(db, dataset_id)
        low_pct, high_pct = get_thresholds(db)
        out = congestion_service.congestion_summary(df, mapping, low_pct, high_pct)
        out["dataset"] = row.name
        return _dumps(out)
    except Exception as exc:  # noqa: BLE001
        return _dumps({"error": str(exc)})
    finally:
        db.close()


@tool
def evaluate_models(dataset_id: int) -> str:
    """List the models already trained and saved for this dataset with their metrics (MAE, MSE, RMSE, R2) and the naive baseline, per horizon."""
    db = SessionLocal()
    try:
        row = db.get(Dataset, dataset_id)
        if row is None:
            return _dumps({"error": f"Dataset {dataset_id} was not found."})
        runs = db.query(ModelRun).filter(ModelRun.dataset_id == dataset_id).order_by(ModelRun.id.desc()).limit(60).all()
        if not runs:
            return _dumps({"dataset": row.name, "models": [], "note": "No model has been trained on this dataset yet. Run predict_traffic first."})
        table: dict[str, list[dict[str, Any]]] = {}
        for r in runs:
            bucket = table.setdefault(r.horizon, [])
            if len(bucket) >= 8:
                continue
            bucket.append(
                {
                    "model_name": r.model_name,
                    "is_baseline": r.is_baseline,
                    "is_best": r.is_best,
                    "metrics": json.loads(r.metrics_json or "{}"),
                    "created_at": jsonable(r.created_at),
                }
            )
        return _dumps({"dataset": row.name, "models_by_horizon": table, "note": "Metrics come from each model's chronological holdout split."})
    except Exception as exc:  # noqa: BLE001
        return _dumps({"error": str(exc)})
    finally:
        db.close()


@tool
def analyze_location(dataset_id: int, location: str) -> str:
    """Deep-dive one location (name as it appears in the dataset): records, mean/max volume, peak hour, congestion band share and whether it is above the dataset average."""
    db = SessionLocal()
    try:
        row, df, mapping = _load(db, dataset_id)
        if "location" not in df.columns:
            return _dumps({"error": "This dataset has no location column."})
        import pandas as pd

        mask = df["location"].astype(str).str.lower().str.contains(str(location).lower(), na=False, regex=False)
        frame = df[mask].copy()
        if frame.empty:
            names = sorted(df["location"].dropna().astype(str).unique().tolist())[:20]
            return _dumps({"error": f"Location '{location}' was not found in this dataset.", "available_locations": names})
        frame["_v"] = pd.to_numeric(frame["traffic_volume"], errors="coerce")
        frame = frame.dropna(subset=["_v"])
        if frame.empty:
            return _dumps({"error": "No numeric traffic volume for this location."})
        low_pct, high_pct = get_thresholds(db)
        thr = congestion_service.compute_thresholds(frame["_v"], low_pct, high_pct)
        bands = congestion_service.classify_volume(frame["_v"], thr)
        all_vals = pd.to_numeric(df["traffic_volume"], errors="coerce").dropna()
        out: dict[str, Any] = {
            "dataset": row.name,
            "location": str(frame["location"].iloc[0]),
            "records": int(len(frame)),
            "mean_volume": round(float(frame["_v"].mean()), 2),
            "max_volume": round(float(frame["_v"].max()), 2),
            "median_volume": round(float(frame["_v"].median()), 2),
            "dataset_mean_volume": round(float(all_vals.mean()), 2) if len(all_vals) else None,
            "above_dataset_average": bool(len(all_vals) and float(frame["_v"].mean()) > float(all_vals.mean())),
            "band_distribution": [{"band": b, "count": int((bands == b).sum())} for b in ("Low", "Medium", "High")],
            "thresholds": thr,
        }
        if "timestamp" in frame.columns and pd.api.types.is_datetime64_any_dtype(frame["timestamp"]):
            v = frame.dropna(subset=["timestamp"])
            if len(v):
                by_hour = v.groupby(v["timestamp"].dt.hour)["_v"].mean()
                out["peak_hour"] = {"hour": int(by_hour.idxmax()), "mean_volume": round(float(by_hour.max()), 2)}
                by_day = v.groupby(v["timestamp"].dt.day_of_week)["_v"].mean()
                days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
                out["busiest_weekday"] = {"day": days[int(by_day.idxmax())], "mean_volume": round(float(by_day.max()), 2)}
        return _dumps(out)
    except Exception as exc:  # noqa: BLE001
        return _dumps({"error": str(exc)})
    finally:
        db.close()


@tool
def generate_report(dataset_id: int, kind: str = "pdf") -> str:
    """Generate a downloadable report for the dataset: kind is pdf, xlsx or csv. The report contains the dataset summary, EDA, congestion, model comparison, predictions and AI explanation when present."""
    db = SessionLocal()
    try:
        row, df, mapping = _load(db, dataset_id)
        kind = (kind or "pdf").lower()
        if kind not in ("pdf", "xlsx", "csv"):
            return _dumps({"error": "kind must be pdf, xlsx or csv."})
        rec = report_service.generate_report(db, row, df, mapping, kind)
        return _dumps({"report_id": rec.id, "kind": rec.kind, "filename": rec.filename, "message": f"Report generated: {rec.filename}"})
    except Exception as exc:  # noqa: BLE001
        return _dumps({"error": str(exc)})
    finally:
        db.close()


TOOLS = [analyze_dataset, predict_traffic, classify_congestion, evaluate_models, analyze_location, generate_report]
