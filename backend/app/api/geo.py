"""Map route: location aggregates, coordinates from the dataset, never invented geography."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.services.map_service import map_summary
from app.services.settings_service import get_thresholds

router = APIRouter(prefix="/api", tags=["map"])


@router.get("/map/{dataset_id}")
def traffic_map(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    low_pct, high_pct = get_thresholds(db)
    out = map_summary(df, mapping, low_pct, high_pct)
    out["dataset"] = {"id": row.id, "name": row.name, "source": row.source}
    return out
