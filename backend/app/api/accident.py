"""Accident risk route — returns an 'unavailable' status when the dataset has no valid labels."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.services.accident_risk_service import accident_risk_analysis

router = APIRouter(prefix="/api", tags=["accident risk"])


@router.get("/accident-risk/{dataset_id}")
def accident_risk(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    out = accident_risk_analysis(df, mapping)
    out["dataset"] = {"id": row.id, "name": row.name, "source": row.source}
    return out
