"""Memory REST — threads, session messages, long-term notes/facts."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Body
from pydantic import BaseModel, Field

from core.memory import store as memory

router = APIRouter()


class LongtermBody(BaseModel):
    notes: Optional[str] = None
    facts: Optional[dict[str, Any]] = None
    append_note: Optional[str] = None


class NoteBody(BaseModel):
    note: str = Field(..., min_length=1)


class SessionCreate(BaseModel):
    title: str = ""


class SessionPatch(BaseModel):
    title: str = Field(..., min_length=1)


@router.get("/api/memory/threads")
def memory_threads():
    try:
        return {"threads": memory.list_threads(limit=50)}
    except Exception as exc:
        return {"threads": [], "error": str(exc)}


@router.post("/api/memory/sessions")
def create_session(payload: SessionCreate | None = None):
    payload = payload or SessionCreate()
    title = (payload.title or "").strip()
    sid = memory.new_session(title)
    return {"ok": True, "session_id": sid, "title": title or "New session"}


@router.get("/api/memory/sessions/{session_id}/messages")
def session_messages(session_id: str, limit: int = 500):
    try:
        # Do NOT ensure_session here — empty chats must not be written to DB.
        msgs = memory.list_messages(session_id, limit=min(limit, 2000))
        return {"ok": True, "session_id": session_id, "messages": msgs}
    except Exception as exc:
        return {"ok": False, "session_id": session_id, "messages": [], "error": str(exc)}


@router.delete("/api/memory/sessions/{session_id}/messages")
def clear_session_messages(session_id: str):
    try:
        memory.clear_messages_only(session_id)
        return {"ok": True, "session_id": session_id}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@router.delete("/api/memory/sessions/{session_id}")
def delete_session(session_id: str):
    try:
        memory.delete_session(session_id)
        return {"ok": True, "removed": session_id}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@router.get("/api/memory/longterm")
def get_longterm():
    try:
        return {"ok": True, **memory.get_longterm()}
    except Exception as exc:
        return {"ok": False, "notes": "", "facts": {}, "error": str(exc)}


@router.put("/api/memory/longterm")
@router.post("/api/memory/longterm")
def put_longterm(payload: LongtermBody = Body(...)):
    """Save long-term memory. Accepts PUT or POST (proxy-friendly)."""
    try:
        # Full replace when notes/facts provided; otherwise append-only.
        if payload.notes is not None or isinstance(payload.facts, dict):
            result = memory.set_longterm(
                notes=payload.notes if payload.notes is not None else None,
                facts_data=payload.facts if isinstance(payload.facts, dict) else None,
            )
        else:
            result = memory.get_longterm()
        if payload.append_note and str(payload.append_note).strip():
            memory.append_longterm_note(str(payload.append_note).strip())
            result = memory.get_longterm()
        return {"ok": True, **result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@router.post("/api/memory/longterm/notes")
@router.put("/api/memory/longterm/notes")
def append_longterm_note(payload: NoteBody = Body(...)):
    note = (payload.note or "").strip()
    if not note:
        return {"ok": False, "error": "note required"}
    try:
        memory.append_longterm_note(note)
        return {"ok": True, **memory.get_longterm()}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@router.patch("/api/memory/sessions/{session_id}")
@router.put("/api/memory/sessions/{session_id}")
def patch_session(session_id: str, payload: SessionPatch = Body(...)):
    title = (payload.title or "").strip()
    if not title:
        return {"ok": False, "error": "title required"}
    try:
        memory.rename_session(session_id, title)
        return {"ok": True, "session_id": session_id, "title": title}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
