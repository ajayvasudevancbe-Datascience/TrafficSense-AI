"""Traffic volume prediction routes: horizon support, training, model list, forecasting."""
from __future__ import annotations

import json
import time

import joblib
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.config import settings
from app.core.db import get_db
from app.models import ModelRun, PredictionRun
from app.schemas import ForecastRequest, TrainRequest
from app.services import prediction_service as ps
from app.utils.jsonable import jsonable
from app.services.activity_service import record_activity

router = APIRouter(prefix="/api/predict", tags=["prediction"])


@router.get("/horizons/{dataset_id}")
def horizons(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    return ps.horizon_support(df)


@router.post("/train")
def train(body: TrainRequest, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, body.dataset_id)
    try:
        result = ps.train_models(df, body.horizon)
    except ps.PredictionError as exc:
        raise HTTPException(status_code=400, detail={"code": "prediction_error", "message": str(exc)}) from exc

    artifacts = result.pop("_artifacts")
    settings.ensure_dirs()
    path = settings.models_dir / f"model_{row.id}_{body.horizon}_{int(time.time())}.joblib"
    joblib.dump(artifacts, path, compress=3)

    baseline_run = ModelRun(
        dataset_id=row.id,
        horizon=body.horizon,
        model_name="Naive lag baseline",
        is_baseline=True,
        is_best=False,
        metrics_json=json.dumps(result["baseline"]),
        features_json=json.dumps(result["features"]),
    )
    db.add(baseline_run)
    runs: list[ModelRun] = []
    for r in result["results"]:
        run = ModelRun(
            dataset_id=row.id,
            horizon=body.horizon,
            model_name=r["model"],
            is_baseline=False,
            is_best=bool(r["is_best"]),
            metrics_json=json.dumps({"mae": r["mae"], "mse": r["mse"], "rmse": r["rmse"], "r2": r["r2"], "beats_baseline": r["beats_baseline"]}),
            features_json=json.dumps(result["features"]),
            artifact_path=str(path) if r["is_best"] else "",
        )
        db.add(run)
        runs.append(run)
    db.commit()
    for run in runs:
        db.refresh(run)
    record_activity(db, row.id, "model_training", "Traffic model trained", f"{body.horizon} · {result['best_model']}")
    db.commit()
    best_run = next((r for r in runs if r.is_best), runs[0] if runs else None)
    return {
        **result,
        "model_runs": [{"id": r.id, "model_name": r.model_name, "is_best": r.is_best, "is_baseline": r.is_baseline} for r in runs],
        "baseline_run_id": baseline_run.id,
        "best_model_run_id": best_run.id if best_run else None,
    }


@router.get("/models/{dataset_id}")
def list_models(dataset_id: int, db: Session = Depends(get_db)):
    load_dataset_or_400(db, dataset_id)
    runs = db.query(ModelRun).filter(ModelRun.dataset_id == dataset_id).order_by(ModelRun.id.desc()).all()
    return {
        "models": [
            {
                "id": r.id,
                "horizon": r.horizon,
                "model_name": r.model_name,
                "is_baseline": r.is_baseline,
                "is_best": r.is_best,
                "metrics": json.loads(r.metrics_json or "{}"),
                "has_artifact": bool(r.artifact_path),
                "created_at": jsonable(r.created_at),
            }
            for r in runs
        ]
    }


@router.post("/forecast")
def forecast(body: ForecastRequest, db: Session = Depends(get_db)):
    run = db.get(ModelRun, body.model_run_id)
    if run is None:
        raise HTTPException(status_code=404, detail={"code": "model_not_found", "message": f"Model run {body.model_run_id} was not found."})
    if not run.artifact_path:
        raise HTTPException(status_code=400, detail={"code": "no_artifact", "message": "This model has no saved artefact. Train a model first so the best one can be saved."})
    try:
        artifact = joblib.load(run.artifact_path)
        points = ps.forecast_from_artifact(artifact, body.periods)
    except ps.PredictionError as exc:
        raise HTTPException(status_code=400, detail={"code": "prediction_error", "message": str(exc)}) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail={"code": "artifact_missing", "message": "The saved model file is missing. Train the model again."}) from exc
    pred = PredictionRun(dataset_id=run.dataset_id, model_run_id=run.id, horizon=run.horizon, periods=body.periods, result_json=json.dumps(points))
    db.add(pred)
    record_activity(db, run.dataset_id, "prediction", "Traffic forecast generated", f"{body.periods} {run.horizon} points · {run.model_name}")
    db.commit()
    db.refresh(pred)
    return {"prediction_id": pred.id, "model_run_id": run.id, "horizon": run.horizon, "periods": body.periods, "points": points}


@router.get("/forecasts/{dataset_id}")
def list_forecasts(dataset_id: int, db: Session = Depends(get_db)):
    load_dataset_or_400(db, dataset_id)
    rows = db.query(PredictionRun).filter(PredictionRun.dataset_id == dataset_id).order_by(PredictionRun.id.desc()).limit(20).all()
    return {
        "forecasts": [
            {
                "id": r.id,
                "model_run_id": r.model_run_id,
                "horizon": r.horizon,
                "periods": r.periods,
                "points": json.loads(r.result_json or "[]"),
                "created_at": jsonable(r.created_at),
            }
            for r in rows
        ]
    }
