"""Settings routes: congestion threshold percentiles and Gemini status."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.schemas import SettingsUpdate
from app.services import gemini_service, settings_service

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def get_settings(db: Session = Depends(get_db)):
    low, high = settings_service.get_thresholds(db)
    return {
        "congestion_low_pct": low,
        "congestion_high_pct": high,
        "gemini": gemini_service.ping(),
    }


@router.put("")
def update_settings(body: SettingsUpdate, db: Session = Depends(get_db)):
    try:
        low, high = settings_service.set_thresholds(db, body.congestion_low_pct, body.congestion_high_pct)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "settings_error", "message": str(exc)}) from exc
    return {"congestion_low_pct": low, "congestion_high_pct": high, "gemini": gemini_service.ping()}
