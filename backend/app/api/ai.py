"""Gemini chatbot and LangGraph agent routes."""
from __future__ import annotations

import json
import base64
import binascii
import secrets
import re

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import load_dataset_or_400
from app.core.db import get_db
from app.core.config import settings
from app.models import AgentRun, ChatMessage, ChatSession
from app.schemas import AgentRequest, ChatRequest
from app.services import agent_service, gemini_service
from app.services.gemini_service import GeminiError
from app.services.provider_manager import provider_manager
from app.services.document_service import DocumentError, extract_text, retrieve_relevant_text
from app.services.route_service import RouteProviderError, compute_route
from app.services.map_service import map_view_summary
from app.services.chat_source_router import plan_sources
from app.utils.jsonable import jsonable

router = APIRouter(prefix="/api", tags=["ai"])


def _route_pair(text: str) -> tuple[str, str] | None:
    """Extract explicit origin/destination phrasing without guessing a missing place."""
    # Handle explicit route and distance questions, including "distance from A to B".
    match = re.search(r"\bfrom\s+(.+?)\s+to\s+(.+?)(?:[?.!,;]|$)", text, re.IGNORECASE)
    if not match:
        match = re.search(r"\breach\s+(.+?)\s+from\s+(.+?)(?:[?.!,;]|$)", text, re.IGNORECASE)
        if match:
            match = _ReverseMatch(match)
    if not match:
        match = re.search(r"\bhow\s+far\s+is\s+(.+?)\s+from\s+(.+?)(?:[?.!,;]|$)", text, re.IGNORECASE)
        if match:
            match = _ReverseMatch(match)
    if not match:
        match = re.search(r"\b(?:distance\s+)?between\s+(.+?)\s+and\s+(.+?)(?:[?.!,;]|$)", text, re.IGNORECASE)
    if not match:
        match = re.search(r"\bdistance\s+(?:from\s+)?(.+?)\s+to\s+(.+?)(?:[?.!,;]|$)", text, re.IGNORECASE)
    if not match:
        return None
    origin, destination = (part.strip(" \t\n\r\"'") for part in match.groups())
    origin = re.sub(r"^(?:between|from)\s+", "", origin, flags=re.IGNORECASE).strip()
    destination = re.sub(r"^to\s+", "", destination, flags=re.IGNORECASE).strip()
    return (origin, destination) if origin and destination else None


class _ReverseMatch:
    """Expose reversed regex groups for 'reach destination from origin' phrasing."""
    def __init__(self, match):
        self.match = match

    def groups(self):
        destination, origin = self.match.groups()
        return origin, destination


def _gemini_http(exc: GeminiError) -> HTTPException:
    status = 503 if exc.code == "not_configured" else 502
    return HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message})


@router.get("/ai/status")
def ai_status():
    return gemini_service.ping()


@router.get("/ai/monitoring")
def ai_monitoring(x_admin_token: str = Header(default="")):
    expected = settings.admin_monitoring_token.strip()
    if not expected:
        raise HTTPException(status_code=404, detail={"code": "monitoring_disabled", "message": "Admin monitoring is not configured."})
    if not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=403, detail={"code": "admin_required", "message": "Admin access is required."})
    return provider_manager.snapshot()


@router.post("/chat")
def chat(body: ChatRequest, db: Session = Depends(get_db)):
    row = df = mapping = None
    if body.dataset_id is not None:
        row, df, mapping = load_dataset_or_400(db, body.dataset_id)
    if not gemini_service.is_configured():
        raise _gemini_http(GeminiError("not_configured", gemini_service.NOT_CONFIGURED_MESSAGE))

    image = None
    if body.image_base64:
        if not body.image_mime_type:
            raise HTTPException(status_code=400, detail={"code": "image_type_required", "message": "Choose a supported image file."})
        try:
            image = (base64.b64decode(body.image_base64, validate=True), body.image_mime_type)
        except (ValueError, binascii.Error) as exc:
            raise HTTPException(status_code=400, detail={"code": "invalid_image", "message": "The image could not be read. Please choose it again."}) from exc

    document_context = None
    if body.document_base64:
        try:
            document_bytes = base64.b64decode(body.document_base64, validate=True)
            extracted = extract_text(body.document_filename or "attachment.txt", document_bytes)
            document_context = retrieve_relevant_text(body.message, extracted)
        except (ValueError, binascii.Error, DocumentError) as exc:
            raise HTTPException(status_code=400, detail={"code": "invalid_document", "message": str(exc)}) from exc

    session = db.get(ChatSession, body.session_id) if body.session_id else None
    if session and (row is None or session.dataset_id != row.id):
        session = None
    if session is None and row is not None:
        session = ChatSession(dataset_id=row.id, title=body.message[:60])
        db.add(session)
        db.commit()
        db.refresh(session)

    prior = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.id.asc())
        .all()
    ) if session else []
    history = [{"role": m.role, "content": m.content} for m in prior] if session else [
        {"role": item["role"], "content": item.get("content", "") if isinstance(item.get("content", ""), str) else ""}
        for item in body.history[-8:]
        if isinstance(item.get("role"), str) and item.get("role") in {"user", "assistant"}
    ]
    if row is not None:
        evidence = gemini_service.build_evidence(db, row, df, mapping, body.message)
    else:
        from app.services.traffic_knowledge_service import knowledge_evidence
        evidence = {"traffic_knowledge": knowledge_evidence(body.message)}
    evidence["source_selection"] = plan_sources(body.message)
    route_info = None
    map_info = None
    route_pair = _route_pair(body.message)
    if route_pair is None and re.search(r"\b(traffic|alternative|fastest|shortest|route|eta|travel time|other|another|that|same|compare|instead|what about)\b", body.message, re.IGNORECASE):
        candidates = reversed(history)
        route_pair = next((pair for item in candidates if item.get("role") == "user" and (pair := _route_pair(item.get("content", "")))), None)
    if route_pair:
        mode = "TWO_WHEELER" if re.search(r"\b(bike|motorcycle|two.?wheeler)\b", body.message, re.IGNORECASE) else "TRANSIT" if re.search(r"\b(bus|train|public transport|metro)\b", body.message, re.IGNORECASE) else "WALK" if re.search(r"\bwalk(?:ing)?\b", body.message, re.IGNORECASE) else "DRIVE"
        try:
            route_info = compute_route(*route_pair, mode=mode)
        except RouteProviderError:
            route_info = {"status": "unavailable", "reason": "OpenStreetMap place lookup or the free OSRM route service is temporarily unavailable. Try again later or add a city and country.", "provider": "OSRM + OpenStreetMap"}
        evidence = {**(evidence or {}), "route_lookup": route_info}
    if re.search(r"\b(map|mapping|location map|map view|show locations|plot locations)\b", body.message, re.IGNORECASE):
        map_info = map_view_summary(df) if df is not None else {
            "available": False,
            "reason": "Load a dataset with mapped latitude and longitude columns to show dataset locations on a map.",
            "coordinate_records": 0,
            "points": [],
        }
        evidence = {**(evidence or {}), "dataset_map": map_info}
    try:
        answer = gemini_service.answer_question(body.message, evidence, history, image=image, document_context=document_context)
        if evidence:
            grounding_text = json.dumps(evidence, ensure_ascii=False, default=str) + "\n" + body.message + "\n" + (document_context or "") + "\n" + "\n".join(item.get("content", "") for item in history)
            unverified = gemini_service.unverified_numbers(answer, grounding_text)
            if unverified:
                correction = ("\nNUMERIC CHECK: Python/SQL evidence did not verify these numbers: " + ", ".join(unverified[:8]) + ". Rewrite the answer using numeric values from the evidence only. If the data does not contain a requested measurement, say it is unavailable.")
                answer = gemini_service.answer_question(body.message + correction, evidence, history, image=image, document_context=document_context)
                remaining = gemini_service.unverified_numbers(answer, grounding_text)
                if remaining:
                    answer = "I could not verify the numerical claims from the available traffic data. Please ask for a specific dataset metric or provide a source column that contains it."
    except GeminiError as exc:
        raise _gemini_http(exc) from exc

    if session:
        db.add(ChatMessage(session_id=session.id, role="user", content=body.message))
        db.add(ChatMessage(session_id=session.id, role="assistant", content=answer))
        db.commit()
    return {"session_id": session.id if session else None, "answer": answer, "route_info": route_info, "map_info": map_info}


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


@router.delete("/chat/sessions/{session_id}")
def delete_chat_session(session_id: int, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "Chat session not found."})
    db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete(synchronize_session=False)
    db.delete(session)
    db.commit()
    return {"deleted": True, "session_id": session_id}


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
