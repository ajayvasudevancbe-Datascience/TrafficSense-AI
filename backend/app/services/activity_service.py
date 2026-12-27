"""Persist user-visible dataset activity without synthesizing history entries."""
from __future__ import annotations

from app.models import ActivityLog


def record_activity(db, dataset_id: int, kind: str, label: str, detail: str = "") -> None:
    db.add(ActivityLog(dataset_id=dataset_id, kind=kind, label=label, detail=detail[:300]))
