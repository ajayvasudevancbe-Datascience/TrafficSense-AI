"""Accident risk route — returns an 'unavailable' status when the dataset has no valid labels."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.services.accident_risk_service import accident_risk_analysis
from app.services.activity_service import record_activity

router = APIRouter(prefix="/api", tags=["accident risk"])


@router.get("/accident-risk/{dataset_id}")
def accident_risk(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    out = accident_risk_analysis(df, mapping)
    label_column = out.get("label_column") or mapping.get("accident_label")
    if label_column and label_column in df.columns:
        out["label_column"] = label_column
        out["class_distribution"] = [{"class": str(label), "records": int(count)} for label, count in df[label_column].dropna().value_counts().items()]
    else:
        out["class_distribution"] = []
    out["dataset"] = {"id": row.id, "name": row.name, "source": row.source}
    record_activity(db, row.id, "accident_risk", "Accident-risk analysis viewed", out.get("label_column") or out.get("reason", "No eligible label"))
    db.commit()
    return out
