"""History management: list and delete datasets, models, predictions, reports, chats and agent runs."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from app.models import (
    AgentRun,
    ActivityLog,
    ChatMessage,
    ChatSession,
    Dataset,
    ModelRun,
    PredictionRun,
    ReportRecord,
    RiskPredictionRecord,
)
from app.utils.jsonable import jsonable


def _models(db, dataset_id: int) -> list[dict[str, Any]]:
    rows = db.query(ModelRun).filter(ModelRun.dataset_id == dataset_id).order_by(ModelRun.id.desc()).all()
    return [
        {
            "id": r.id,
            "horizon": r.horizon,
            "model_name": r.model_name,
            "is_baseline": r.is_baseline,
            "is_best": r.is_best,
            "metrics": json.loads(r.metrics_json or "{}"),
            "created_at": jsonable(r.created_at),
        }
        for r in rows
    ]


def _predictions(db, dataset_id: int) -> list[dict[str, Any]]:
    rows = db.query(PredictionRun).filter(PredictionRun.dataset_id == dataset_id).order_by(PredictionRun.id.desc()).all()
    return [
        {
            "id": r.id,
            "horizon": r.horizon,
            "periods": r.periods,
            "model_run_id": r.model_run_id,
            "preview": json.loads(r.result_json or "[]")[:5],
            "created_at": jsonable(r.created_at),
        }
        for r in rows
    ]


def _reports(db, dataset_id: int) -> list[dict[str, Any]]:
    rows = db.query(ReportRecord).filter(ReportRecord.dataset_id == dataset_id).order_by(ReportRecord.id.desc()).all()
    return [{"id": r.id, "kind": r.kind, "filename": r.filename, "created_at": jsonable(r.created_at)} for r in rows]


def _chats(db, dataset_id: int) -> list[dict[str, Any]]:
    rows = db.query(ChatSession).filter(ChatSession.dataset_id == dataset_id).order_by(ChatSession.id.desc()).all()
    out = []
    for s in rows:
        count = db.query(ChatMessage).filter(ChatMessage.session_id == s.id).count()
        out.append({"id": s.id, "title": s.title, "messages": count, "created_at": jsonable(s.created_at)})
    return out


def _agent_runs(db, dataset_id: int) -> list[dict[str, Any]]:
    rows = db.query(AgentRun).filter(AgentRun.dataset_id == dataset_id).order_by(AgentRun.id.desc()).all()
    return [{"id": r.id, "request": r.request, "answer": r.answer[:400], "created_at": jsonable(r.created_at)} for r in rows]


def history_overview(db) -> dict[str, Any]:
    datasets = db.query(Dataset).order_by(Dataset.id.desc()).all()
    entries = []
    for d in datasets:
        entries.append(
            {
                "id": d.id,
                "name": d.name,
                "source": d.source,
                "rows": d.rows,
                "uploaded_at": jsonable(d.uploaded_at),
                "models": _models(db, d.id)[:12],
                "predictions": _predictions(db, d.id)[:12],
                "reports": _reports(db, d.id),
                "chats": _chats(db, d.id),
                "agent_runs": _agent_runs(db, d.id)[:8],
                "activities": [
                    {"id": a.id, "kind": a.kind, "label": a.label, "detail": a.detail, "created_at": jsonable(a.created_at)}
                    for a in db.query(ActivityLog).filter(ActivityLog.dataset_id == d.id).order_by(ActivityLog.id.desc()).limit(30).all()
                ],
            }
        )
    return {"datasets": entries}


def delete_dataset(db, dataset_id: int) -> dict[str, Any]:
    row = db.get(Dataset, dataset_id)
    if row is None:
        raise ValueError(f"Dataset {dataset_id} was not found.")

    for m in db.query(ModelRun).filter(ModelRun.dataset_id == dataset_id).all():
        _remove_file(m.artifact_path)
    for rep in db.query(ReportRecord).filter(ReportRecord.dataset_id == dataset_id).all():
        _remove_file(rep.path)
    for session in db.query(ChatSession).filter(ChatSession.dataset_id == dataset_id).all():
        db.query(ChatMessage).filter(ChatMessage.session_id == session.id).delete()
        db.delete(session)
    db.query(PredictionRun).filter(PredictionRun.dataset_id == dataset_id).delete()
    db.query(RiskPredictionRecord).filter(RiskPredictionRecord.dataset_id == dataset_id).delete()
    db.query(ModelRun).filter(ModelRun.dataset_id == dataset_id).delete()
    db.query(ReportRecord).filter(ReportRecord.dataset_id == dataset_id).delete()
    db.query(AgentRun).filter(AgentRun.dataset_id == dataset_id).delete()
    db.query(ActivityLog).filter(ActivityLog.dataset_id == dataset_id).delete()
    if row.source != "sample":
        _remove_file(row.stored_path)
    db.delete(row)
    db.commit()
    return {"deleted": dataset_id}


def delete_item(db, kind: str, item_id: int) -> dict[str, Any]:
    """Delete one history item: report | prediction | chat | agent_run | model."""
    if kind == "report":
        row = db.get(ReportRecord, item_id)
        if not row:
            raise ValueError("Report not found.")
        _remove_file(row.path)
        db.delete(row)
    elif kind == "prediction":
        row = db.get(PredictionRun, item_id)
        if not row:
            raise ValueError("Prediction not found.")
        db.delete(row)
    elif kind == "chat":
        row = db.get(ChatSession, item_id)
        if not row:
            raise ValueError("Chat session not found.")
        db.query(ChatMessage).filter(ChatMessage.session_id == row.id).delete()
        db.delete(row)
    elif kind == "agent_run":
        row = db.get(AgentRun, item_id)
        if not row:
            raise ValueError("Agent run not found.")
        db.delete(row)
    elif kind == "model":
        row = db.get(ModelRun, item_id)
        if not row:
            raise ValueError("Model run not found.")
        _remove_file(row.artifact_path)
        db.delete(row)
    else:
        raise ValueError("Unknown history item type. Use report, prediction, chat, agent_run or model.")
    db.commit()
    return {"deleted": item_id, "kind": kind}


def _remove_file(path: str) -> None:
    if not path:
        return
    p = Path(path)
    try:
        if p.is_file():
            p.unlink()
        elif p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass
