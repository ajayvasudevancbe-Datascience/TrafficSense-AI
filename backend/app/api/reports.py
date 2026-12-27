"""Report routes: generate and download PDF / Excel / CSV reports."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.models import ReportRecord
from app.schemas import ReportRequest
from app.services.report_service import generate_report
from app.utils.jsonable import jsonable

router = APIRouter(prefix="/api/reports", tags=["reports"])

MEDIA = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
}


@router.post("")
def create_report(body: ReportRequest, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, body.dataset_id)
    try:
        rec = generate_report(db, row, df, mapping, body.kind)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "report_error", "message": str(exc)}) from exc
    return {"report": {"id": rec.id, "dataset_id": rec.dataset_id, "kind": rec.kind, "filename": rec.filename, "created_at": jsonable(rec.created_at)}}


@router.get("/list/{dataset_id}")
def list_reports(dataset_id: int, db: Session = Depends(get_db)):
    load_dataset_or_400(db, dataset_id)
    rows = db.query(ReportRecord).filter(ReportRecord.dataset_id == dataset_id).order_by(ReportRecord.id.desc()).all()
    return {"reports": [{"id": r.id, "dataset_id": r.dataset_id, "kind": r.kind, "filename": r.filename, "created_at": jsonable(r.created_at)} for r in rows]}


@router.get("/download/{report_id}")
def download_report(report_id: int, db: Session = Depends(get_db)):
    rec = db.get(ReportRecord, report_id)
    if rec is None:
        raise HTTPException(status_code=404, detail={"code": "report_not_found", "message": "Report not found."})
    path = Path(rec.path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail={"code": "report_file_missing", "message": "The report file is missing from disk. Generate it again."})
    return FileResponse(path, media_type=MEDIA.get(rec.kind, "application/octet-stream"), filename=rec.filename)
