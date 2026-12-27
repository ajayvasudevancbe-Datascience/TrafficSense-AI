"""Traffic Risk Intelligence training, prediction, and stored summaries."""
from __future__ import annotations

import json
import uuid

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.models import RiskModelRun, RiskPredictionRecord
from app.services import risk_service
from app.services.activity_service import record_activity

router = APIRouter(prefix="/api/risk", tags=["traffic risk intelligence"])


def _latest_model(db: Session, model_type: str) -> RiskModelRun | None:
    return db.query(RiskModelRun).filter(RiskModelRun.model_type == model_type).order_by(RiskModelRun.id.desc()).first()


def risk_summary(db: Session, row, df: pd.DataFrame, mapping: dict) -> dict:
    model_runs = [_latest_model(db, model_type) for model_type in risk_service.MODEL_TYPES]
    latest_record = db.query(RiskPredictionRecord).filter(RiskPredictionRecord.dataset_id == row.id).order_by(RiskPredictionRecord.id.desc()).first()
    prediction = None
    if latest_record:
        records = db.query(RiskPredictionRecord).filter(
            RiskPredictionRecord.dataset_id == row.id,
            RiskPredictionRecord.batch_id == latest_record.batch_id,
        ).order_by(RiskPredictionRecord.source_row.asc()).all()
        counts = {label: sum(record.predicted_congestion == label for record in records) for label in risk_service.LABELS}
        risk_counts = {label: sum(record.predicted_risk == label for record in records) for label in risk_service.LABELS}
        roads = []
        grouped: dict[str, list[RiskPredictionRecord]] = {}
        for record in records:
            grouped.setdefault(record.road_name, []).append(record)
        for road_name, road_records in grouped.items():
            volumes = [record.actual_volume for record in road_records if record.actual_volume is not None]
            roads.append({
                "road_name": road_name,
                "records": len(road_records),
                "mean_risk_score": round(sum(record.road_risk_score for record in road_records) / len(road_records), 2),
                "high_risk_records": sum(record.predicted_risk == "High" for record in road_records),
                "predicted_risk": max(risk_service.LABELS, key=lambda label: sum(record.predicted_risk == label for record in road_records)),
                "predicted_congestion": max(risk_service.LABELS, key=lambda label: sum(record.predicted_congestion == label for record in road_records)),
                "mean_observed_volume": round(sum(volumes) / len(volumes), 2) if volumes else None,
            })
        roads.sort(key=lambda value: value["mean_risk_score"], reverse=True)
        prediction = {
            "batch_id": latest_record.batch_id,
            "created_at": latest_record.created_at.isoformat() if latest_record.created_at else None,
            "total_predictions": len(records),
            "congestion_distribution": [{"band": label, "count": counts[label]} for label in risk_service.LABELS],
            "risk_distribution": [{"band": label, "count": risk_counts[label]} for label in risk_service.LABELS],
            "high_risk_roads": sum(road["predicted_risk"] == "High" for road in roads),
            "volume_alerts": sum(record.volume_alert for record in records),
            "abnormal_traffic_records": sum(record.abnormal_traffic for record in records),
            "road_comparison": roads,
            "records": [
                {"road_name": record.road_name, "timestamp": record.timestamp, "actual_volume": record.actual_volume,
                 "actual_congestion": record.actual_congestion, "predicted_congestion": record.predicted_congestion,
                 "congestion_confidence": record.congestion_confidence, "predicted_risk": record.predicted_risk,
                 "road_risk_score": record.road_risk_score, "volume_alert": record.volume_alert,
                 "abnormal_traffic": record.abnormal_traffic, "anomaly_score": record.anomaly_score}
                for record in records[:100]
            ],
            "historical_prediction_records": db.query(RiskPredictionRecord).filter(RiskPredictionRecord.dataset_id == row.id).count(),
        }

    label_column = mapping.get("accident_label")
    if not label_column or label_column not in df.columns:
        label_column = "accident_label" if "accident_label" in df.columns else None
    actual_accidents = {"status": "unavailable", "label_column": None, "records": 0, "distribution": [], "note": "This dataset has no mapped accident label. Model-estimated road risk is shown separately and is not an observed accident count."}
    if label_column:
        counts = df[label_column].dropna().astype(str).value_counts()
        actual_accidents = {
            "status": "observed",
            "label_column": label_column,
            "records": int(counts.sum()),
            "distribution": [{"class": str(name), "records": int(count)} for name, count in counts.items()],
            "note": "Counts come from the selected dataset's mapped accident label.",
        }
    return {
        "dataset": {"id": row.id, "name": row.name, "source": row.source, "synthetic": row.source == "sample"},
        "models": [risk_service.model_run_payload(model) if model else None for model in model_runs],
        "prediction": prediction,
        "actual_accidents": actual_accidents,
        "training_datasets": risk_service.training_catalog(),
    }


@router.get("/{dataset_id}")
def get_risk_intelligence(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    return risk_summary(db, row, df, mapping)


@router.post("/train")
def train_risk_models(db: Session = Depends(get_db)):
    try:
        results = risk_service.train_all_models()
        saved = []
        for result in results:
            artifact_path = risk_service.save_artifact(result.pop("_artifact"), result["model_type"])
            run = RiskModelRun(
                model_type=result["model_type"], model_name=result["model_name"], algorithm=result["algorithm"],
                metrics_json=json.dumps(result["metrics"]), confusion_json=json.dumps(result["confusion_matrix"]),
                class_labels_json=json.dumps(result["class_labels"]), features_json=json.dumps(result["features"]),
                training_source=result["training_source"], train_samples=result["train_samples"],
                test_samples=result["test_samples"], artifact_path=artifact_path,
            )
            db.add(run)
            db.flush()
            saved.append(risk_service.model_run_payload(run))
        db.commit()
        return {"models": saved, "training_datasets": risk_service.training_catalog()}
    except risk_service.RiskTrainingError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail={"code": "risk_training_error", "message": str(exc)}) from exc
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail={"code": "risk_training_failed", "message": "Risk model training failed. Check the training data and server log."}) from exc


@router.post("/{dataset_id}/predict")
def predict_dataset_risk(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    congestion = _latest_model(db, "congestion")
    road_risk = _latest_model(db, "road_risk")
    if not congestion or not road_risk:
        raise HTTPException(status_code=400, detail={"code": "risk_models_missing", "message": "Train both Random Forest risk models first."})
    try:
        congestion_artifact = risk_service.load_artifact(congestion.artifact_path)
        risk_artifact = risk_service.load_artifact(road_risk.artifact_path)
        records = risk_service.infer_rows(df, mapping, congestion_artifact, risk_artifact)
    except risk_service.RiskTrainingError as exc:
        raise HTTPException(status_code=400, detail={"code": "risk_prediction_error", "message": str(exc)}) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail={"code": "risk_prediction_failed", "message": "Risk prediction failed. Please retrain the models and try again."}) from exc
    batch_id = str(uuid.uuid4())
    for record in records:
        db.add(RiskPredictionRecord(
            dataset_id=row.id, batch_id=batch_id, congestion_model_id=congestion.id, road_risk_model_id=road_risk.id,
            source_row=record["source_row"], road_name=record["road_name"], timestamp=record["timestamp"],
            actual_volume=record["actual_volume"], actual_congestion=record["actual_congestion"],
            predicted_congestion=record["predicted_congestion"], congestion_confidence=record["congestion_confidence"],
            predicted_risk=record["predicted_risk"], road_risk_score=record["road_risk_score"],
            volume_alert=record["volume_alert"], abnormal_traffic=record["abnormal_traffic"], anomaly_score=record["anomaly_score"],
        ))
    record_activity(db, row.id, "risk_prediction", "Traffic risk predictions generated", f"{len(records)} dataset records")
    db.commit()
    return risk_summary(db, row, df, mapping)
