"""Dataset routes: upload, list, preview, mapping, delete."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.models import Dataset
from app.schemas import MappingUpdate
from app.services import dataset_service as ds
from app.services import history_service
from app.services.map_service import map_view_summary
from app.services.activity_service import record_activity

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


@router.get("")
def list_datasets(db: Session = Depends(get_db)):
    rows = db.query(Dataset).order_by(Dataset.id.desc()).all()
    return {"datasets": [ds.dataset_to_dict(r) for r in rows]}


@router.post("/upload")
async def upload_dataset(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    try:
        row = ds.ingest_upload(db, file.filename or "upload.csv", content)
    except ds.DatasetError as exc:
        raise HTTPException(status_code=400, detail={"code": "invalid_dataset", "message": str(exc)}) from exc
    record_activity(db, row.id, "dataset_upload", "Dataset uploaded", row.name)
    db.commit()
    return {"dataset": ds.dataset_to_dict(row)}


@router.post("/sample")
def load_sample(db: Session = Depends(get_db)):
    try:
        row = ds.ingest_sample(db)
    except ds.DatasetError as exc:
        raise HTTPException(status_code=400, detail={"code": "sample_missing", "message": str(exc)}) from exc
    record_activity(db, row.id, "dataset_upload", "Sample dataset loaded", row.name)
    db.commit()
    return {"dataset": ds.dataset_to_dict(row)}


@router.get("/{dataset_id}")
def get_dataset(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    return {
        "dataset": ds.dataset_to_dict(row),
        "preview": ds.preview(df),
        "validation": {"rows": int(len(df)), "columns": list(map(str, df.columns))},
    }


@router.get("/{dataset_id}/preview")
def preview_dataset(dataset_id: int, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, dataset_id)
    return ds.preview(df)


@router.get("/{dataset_id}/map")
def dataset_map_view(dataset_id: int, db: Session = Depends(get_db)):
    _, df, _ = load_dataset_or_400(db, dataset_id)
    return map_view_summary(df)


@router.patch("/{dataset_id}/mapping")
def update_mapping(dataset_id: int, body: MappingUpdate, db: Session = Depends(get_db)):
    row = db.get(Dataset, dataset_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "dataset_not_found", "message": f"Dataset {dataset_id} was not found."})
    stored = ds.read_dataframe(row.original_filename or "data.csv", __import__("pathlib").Path(row.stored_path).read_bytes())
    stored = ds.normalize_columns(stored)
    current = json.loads(row.mapping_json or "{}")
    updates = body.model_dump(exclude_unset=True)
    for role, value in updates.items():
        if value is None:
            current[role] = None
            continue
        cols = [value] if isinstance(value, str) else list(value)
        for c in cols:
            if c not in stored.columns:
                raise HTTPException(status_code=400, detail={"code": "unknown_column", "message": f"Column '{c}' is not in this dataset."})
        current[role] = value
    profile = ds.build_profile(stored, current)
    row.mapping_json = json.dumps(current)
    row.profile_json = json.dumps(profile)
    db.commit()
    db.refresh(row)
    return {"dataset": ds.dataset_to_dict(row)}


@router.post("/{dataset_id}/mapping/auto")
def auto_map_dataset(dataset_id: int, db: Session = Depends(get_db)):
    row = db.get(Dataset, dataset_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "dataset_not_found", "message": f"Dataset {dataset_id} was not found."})
    try:
        frame = ds.normalize_columns(ds.read_dataframe(row.original_filename or "data.csv", Path(row.stored_path).read_bytes()))
        ds.validate_dataframe(frame)
    except (OSError, ds.DatasetError) as exc:
        raise HTTPException(status_code=400, detail={"code": "mapping_failed", "message": str(exc)}) from exc
    mapping = ds.detect_roles(frame)["suggested"]
    row.mapping_json = json.dumps(mapping)
    row.profile_json = json.dumps(ds.build_profile(frame, mapping))
    record_activity(db, row.id, "analysis", "Column mapping detected", "Automatically mapped columns based on this dataset")
    db.commit()
    db.refresh(row)
    return {"dataset": ds.dataset_to_dict(row)}


@router.delete("/{dataset_id}")
def delete_dataset(dataset_id: int, db: Session = Depends(get_db)):
    try:
        return history_service.delete_dataset(db, dataset_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail={"code": "dataset_not_found", "message": str(exc)}) from exc
