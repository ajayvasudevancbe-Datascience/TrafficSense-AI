"""EDA and dashboard routes."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.models import Dataset
from app.services import dashboard_service
from app.services.eda_service import run_eda
from app.services.activity_service import record_activity

router = APIRouter(prefix="/api", tags=["analysis"])


@router.get("/eda/{dataset_id}")
def eda(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    record_activity(db, row.id, "analysis", "Dataset analysis viewed", "EDA summary loaded")
    db.commit()
    return run_eda(df, mapping)


@router.get("/dashboard")
def dashboard_latest(period: Literal["daily", "weekly", "monthly"] = Query(default="daily"), db: Session = Depends(get_db)):
    row = db.query(Dataset).order_by(Dataset.id.desc()).first()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "no_dataset", "message": "No dataset loaded yet. Upload one or load the sample dataset."})
    return _dashboard(db, row, period)


@router.get("/dashboard/{dataset_id}")
def dashboard(dataset_id: int, period: Literal["daily", "weekly", "monthly"] = Query(default="daily"), db: Session = Depends(get_db)):
    row, _, _ = load_dataset_or_400(db, dataset_id)
    return _dashboard(db, row, period)


def _dashboard(db, row: Dataset, period: str = "daily"):
    _, df, mapping = load_dataset_or_400(db, row.id)
    return dashboard_service.dashboard_summary(db, row, df, mapping, period)
