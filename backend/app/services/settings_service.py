"""User-adjustable settings stored in SQLite (congestion thresholds)."""
from __future__ import annotations

from app.core.config import settings as app_settings
from app.models import AppSetting

LOW_KEY = "congestion_low_pct"
HIGH_KEY = "congestion_high_pct"


def get_thresholds(db) -> tuple[float, float]:
    low = db.get(AppSetting, LOW_KEY)
    high = db.get(AppSetting, HIGH_KEY)
    low_val = float(low.value) if low else float(app_settings.congestion_low_pct)
    high_val = float(high.value) if high else float(app_settings.congestion_high_pct)
    return low_val, high_val


def set_thresholds(db, low: float | None, high: float | None) -> tuple[float, float]:
    cur_low, cur_high = get_thresholds(db)
    new_low = cur_low if low is None else float(low)
    new_high = cur_high if high is None else float(high)
    if new_low >= new_high:
        raise ValueError("The low threshold percentile must be below the high threshold percentile.")
    if low is not None:
        db.merge(AppSetting(key=LOW_KEY, value=new_low))
    if high is not None:
        db.merge(AppSetting(key=HIGH_KEY, value=new_high))
    db.commit()
    return new_low, new_high
