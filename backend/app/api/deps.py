"""Shared helpers for API routes."""
from __future__ import annotations

from fastapi import HTTPException

from app.services.dataset_service import DatasetError, dataset_frame_and_mapping


def load_dataset_or_400(db, dataset_id: int):
    try:
        return dataset_frame_and_mapping(db, dataset_id)
    except DatasetError as exc:
        raise HTTPException(status_code=404, detail={"code": "dataset_not_found", "message": str(exc)}) from exc
