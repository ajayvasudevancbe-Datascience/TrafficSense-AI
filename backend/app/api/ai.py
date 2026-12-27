"""Gemini chatbot and LangGraph agent routes."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.models import AgentRun, ChatMessage, ChatSession
from app.schemas import AgentRequest, ChatRequest
from app.services import agent_service, gemini_service
from app.services.gemini_service import GeminiError
from app.utils.jsonable import jsonable

router = APIRouter(prefix="/api", tags=["ai"])


def _gemini_http(exc: GeminiError) -> HTTPException:
    status = 503 if exc.code == "not_configured" else 502
    return HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message})


@router.get("/ai/status")
def ai_status():
    return gemini_service.ping()


@router.post("/chat")
def chat(body: ChatRequest, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, body.dataset_id)
    if not gemini_service.is_configured():
        raise _gemini_http(GeminiError("not_configured", gemini_service.NOT_CONFIGURED_MESSAGE))

    session = db.get(ChatSession, body.session_id) if body.session_id else None
    if session is None:
        session = ChatSession(dataset_id=row.id, title=body.message[:60])
        db.add(session)
        db.commit()
        db.refresh(session)

    prior = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.id.asc())
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in prior]
    evidence = gemini_service.build_evidence(db, row, df, mapping)
    try:
        answer = gemini_service.answer_question(body.message, evidence, history)
    except GeminiError as exc:
        raise _gemini_http(exc) from exc

    db.add(ChatMessage(session_id=session.id, role="user", content=body.message))
    db.add(ChatMessage(session_id=session.id, role="assistant", content=answer))
    db.commit()
    return {"session_id": session.id, "answer": answer}


@router.get("/chat/sessions/{dataset_id}")
def chat_sessions(dataset_id: int, db: Session = Depends(get_db)):
    load_dataset_or_400(db, dataset_id)
    rows = db.query(ChatSession).filter(ChatSession.dataset_id == dataset_id).order_by(ChatSession.id.desc()).all()
    return {
        "sessions": [
            {"id": s.id, "title": s.title, "created_at": jsonable(s.created_at), "messages": db.query(ChatMessage).filter(ChatMessage.session_id == s.id).count()}
            for s in rows
        ]
    }


@router.get("/chat/sessions/{session_id}/messages")
def chat_messages(session_id: int, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "Chat session not found."})
    rows = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.id.asc()).all()
    return {
        "session_id": session.id,
        "title": session.title,
        "messages": [{"id": m.id, "role": m.role, "content": m.content, "created_at": jsonable(m.created_at)} for m in rows],
    }


@router.post("/agent/run")
def agent_run(body: AgentRequest, db: Session = Depends(get_db)):
    row, df, mapping = load_dataset_or_400(db, body.dataset_id)
    if not gemini_service.is_configured():
        raise _gemini_http(GeminiError("not_configured", gemini_service.NOT_CONFIGURED_MESSAGE))
    try:
        result = agent_service.run_agent(body.dataset_id, body.request)
    except GeminiError as exc:
        raise _gemini_http(exc) from exc
    record = AgentRun(
        dataset_id=row.id,
        request=body.request,
        steps_json=json.dumps(result["steps"], default=str),
        answer=result["answer"],
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"id": record.id, **result}


@router.get("/agent/runs/{dataset_id}")
def agent_runs(dataset_id: int, db: Session = Depends(get_db)):
    load_dataset_or_400(db, dataset_id)
    rows = db.query(AgentRun).filter(AgentRun.dataset_id == dataset_id).order_by(AgentRun.id.desc()).limit(20).all()
    return {
        "runs": [
            {"id": r.id, "request": r.request, "answer": r.answer, "steps": json.loads(r.steps_json or "[]"), "created_at": jsonable(r.created_at)}
            for r in rows
        ]
    }
