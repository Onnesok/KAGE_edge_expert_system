"""Chat turn (non-streaming REST fallback) + stop + memory threads."""

from __future__ import annotations

from fastapi import APIRouter

from core.session import manager as session_manager

router = APIRouter()


@router.post("/api/chat/turn")
async def chat_turn(payload: dict):
    message = (payload.get("message") or "").strip()
    if not message:
        return {"ok": False, "error": "No message provided", "response": ""}
    session_id = payload.get("session_id") or "rest"
    try:
        result = await session_manager.submit(
            session_id, message, streaming=False, images=payload.get("images")
        )
    except Exception as exc:
        return {"ok": False, "error": str(exc), "response": ""}
    if result.get("busy"):
        return {"ok": False, "busy": True, "error": result.get("error"), "response": ""}
    return result


@router.post("/api/chat/stop")
async def chat_stop(payload: dict):
    session_id = payload.get("session_id") or "rest"
    return await session_manager.stop(session_id)


@router.post("/api/chat")
async def chat_legacy(payload: dict):
    message = (payload.get("message") or "").strip()
    if not message:
        return {"error": "No message provided"}
    session_id = payload.get("session_id") or "rest"
    result = await session_manager.submit(session_id, message, streaming=False)
    return {
        "response": result.get("response", ""),
        "route": result.get("route"),
        "route_reason": result.get("route_reason"),
        "tools_used": result.get("tools_used", []),
        "disclaimer": result.get("disclaimer"),
    }
