"""Congestion detection route."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.services.congestion_service import congestion_summary
from app.services.settings_service import get_thresholds

router = APIRouter(prefix="/api", tags=["congestion"])


@router.get("/congestion/{dataset_id}")
def congestion(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    low_pct, high_pct = get_thresholds(db)
    try:
        out = congestion_summary(df, mapping, low_pct, high_pct)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "congestion_error", "message": str(exc)}) from exc
    out["dataset"] = {"id": row.id, "name": row.name, "source": row.source}
    return out
