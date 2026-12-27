"""History routes: overview plus delete operations."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.services import history_service

router = APIRouter(prefix="/api/history", tags=["history"])


@router.get("")
def history(db: Session = Depends(get_db)):
    return history_service.history_overview(db)


@router.delete("/datasets/{dataset_id}")
def delete_dataset(dataset_id: int, db: Session = Depends(get_db)):
    try:
        return history_service.delete_dataset(db, dataset_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail={"code": "dataset_not_found", "message": str(exc)}) from exc


@router.delete("/items/{kind}/{item_id}")
def delete_item(kind: str, item_id: int, db: Session = Depends(get_db)):
    try:
        return history_service.delete_item(db, kind, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail={"code": "item_not_found", "message": str(exc)}) from exc
