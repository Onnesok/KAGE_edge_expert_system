"""Single typed WebSocket control plane (OpenClaw-style req/res + push events).

Client -> server frames:
  {"type":"req","id":"...","method":"<m>","params":{...}}
  Legacy frames from older kage-web are also accepted (type: chat|tool_call|camera|voice|system).

Server -> client frames:
  {"type":"res","id":"...","ok":true,"payload":{...}}         # reply to a req
  {"type":"event","event":"<name>","payload":{...},"ts":...}  # server push

Push events include: welcome, route, status, token, stream_start, stream_end,
tool_start, tool_result, ask-permission, cancelled, error, final, camera, voice_state.

The read loop is its own task, so `stop` / `permission_response` arrive mid-turn.
"""

from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core.runtime import run_blocking
from core.schemas import event, new_id
from core.services.camera import camera
from core.session import manager as session_manager
from core.tools.base import ToolContext
from core.tools.registry import registry

router = APIRouter()


async def _res(ws: WebSocket, req_id: str, ok: bool, payload=None, error: str = ""):
    frame = {"type": "res", "id": req_id, "ok": ok}
    if ok:
        frame["payload"] = payload if payload is not None else {}
    else:
        frame["error"] = error
    await ws.send_json(frame)


async def _handle(ws: WebSocket, session_id: str, method: str, params: dict, req_id: str):
    params = params or {}

    if method == "chat":
        message = (params.get("message") or "").strip()
        if not message:
            await _res(ws, req_id, False, error="empty message")
            return
        result = await session_manager.submit(
            session_id, message, streaming=True, images=params.get("images")
        )
        await _res(ws, req_id, result.get("ok", True), result)
        return

    if method in ("stop", "interrupt"):
        result = await session_manager.stop(session_id)
        await _res(ws, req_id, True, result)
        return

    if method in ("permission_response", "permission-response"):
        ok = session_manager.resolve_permission(
            session_id, params.get("id", ""), bool(params.get("allow"))
        )
        await _res(ws, req_id, ok, {"resolved": ok})
        return

    if method in ("clear_history", "clear-history"):
        result = await session_manager.clear_history(session_id)
        await _res(ws, req_id, True, result)
        return

    if method == "tool_run":
        tool = (params.get("tool") or "").strip()
        result = await registry.execute(
            tool, params.get("params") or {}, ToolContext(session_id=session_id)
        )
        await session_manager.emit_to(
            session_id,
            "tool_result",
            {"name": tool, "ok": result.ok, "content": result.content, "attachments": result.attachments},
        )
        await _res(ws, req_id, result.ok, {"result": result.content, "attachments": result.attachments})
        return

    if method == "camera":
        await _handle_camera(ws, session_id, params, req_id)
        return

    if method == "voice":
        await _handle_voice(ws, session_id, params, req_id)
        return

    if method in ("get_status", "status"):
        session = session_manager.get_or_create(session_id)
        await _res(ws, req_id, True, {"status": session.status, "busy": session.busy})
        return

    await _res(ws, req_id, False, error=f"unknown method: {method}")


async def _handle_camera(ws: WebSocket, session_id: str, params: dict, req_id: str):
    action = (params.get("action") or "").lower()
    if action in ("start", "start_stream"):
        res = await run_blocking(camera.start)
        await session_manager.emit_to(session_id, "camera", {"action": "start", **res})
        await _res(ws, req_id, res.get("ok", False), res)
    elif action in ("stop", "stop_stream"):
        res = await run_blocking(camera.stop)
        await session_manager.emit_to(session_id, "camera", {"action": "stop", **res})
        await _res(ws, req_id, True, res)
    elif action == "take_photo":
        res = await run_blocking(camera.take_photo, params.get("filename") or "photo.jpg")
        attachments = []
        if res.get("ok"):
            from core.services.files import extract_attachments

            attachments = extract_attachments(res["path"])
        await session_manager.emit_to(
            session_id, "camera", {"action": "photo", **res, "attachments": attachments}
        )
        await _res(ws, req_id, res.get("ok", False), {**res, "attachments": attachments})
    elif action == "analyze_frame":
        result = await registry.execute(
            "take_and_analyze_photo",
            {"prompt": params.get("prompt") or "Describe what you see."},
            ToolContext(session_id=session_id, route="visual_vlm"),
        )
        await session_manager.emit_to(
            session_id,
            "camera",
            {"action": "analysis", "content": result.content, "attachments": result.attachments},
        )
        await _res(ws, req_id, result.ok, {"result": result.content, "attachments": result.attachments})
    else:
        await _res(ws, req_id, False, error=f"unknown camera action: {action}")


async def _handle_voice(ws: WebSocket, session_id: str, params: dict, req_id: str):
    action = (params.get("action") or "").lower()
    if action == "speak":
        from core.services import voice

        res = await run_blocking(voice.speak, params.get("text") or "")
        await _res(ws, req_id, res.get("ok", False), res)
    elif action in ("toggle", "set"):
        enabled = bool(params.get("enabled", action == "toggle"))
        await session_manager.emit_to(session_id, "voice_state", {"enabled": enabled})
        await _res(ws, req_id, True, {"enabled": enabled})
    else:
        await _res(ws, req_id, False, error=f"unknown voice action: {action}")


def _normalize_legacy(data: dict) -> tuple[str, dict, str]:
    """Map old kage-web frames onto the new method dispatch."""
    t = data.get("type")
    req_id = data.get("id") or new_id("req")
    if t == "req":
        return data.get("method", ""), data.get("params") or {}, req_id
    if t == "chat":
        return "chat", {"message": data.get("message", "")}, req_id
    if t == "tool_call":
        return "tool_run", {"tool": data.get("tool"), "params": data.get("params")}, req_id
    if t == "camera":
        return "camera", {"action": data.get("action"), "prompt": data.get("prompt"), "filename": data.get("filename")}, req_id
    if t == "voice":
        return "voice", {"action": data.get("action"), "text": data.get("text"), "enabled": data.get("enabled")}, req_id
    if t == "system":
        action = data.get("action")
        if action == "clear_history":
            return "clear_history", {}, req_id
        return "get_status", {}, req_id
    return t or "", data.get("params") or {}, req_id


@router.websocket("/ws")
@router.websocket("/")
async def gateway(ws: WebSocket):
    await ws.accept()
    session_id = ws.query_params.get("session") or new_id("sess")
    session_manager.subscribe(session_id, ws)
    await ws.send_json(event("welcome", session_id=session_id))

    try:
        while True:
            data = await ws.receive_json()
            method, params, req_id = _normalize_legacy(data)
            if not method:
                await _res(ws, req_id, False, error="missing method")
                continue
            try:
                await _handle(ws, session_id, method, params, req_id)
            except Exception as exc:
                await _res(ws, req_id, False, error=str(exc))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        session_manager.unsubscribe(session_id, ws)
        # If nobody is watching this session anymore, release the camera.
        session = session_manager.get(session_id)
        if session and not session.subscribers and camera.is_running():
            try:
                await run_blocking(camera.stop)
            except Exception:
                pass
