"""SessionManager — per-session lifecycle, concurrency, cancellation, events.

Borrows OpenClaw's "serialize per session" (one turn at a time per session; many
sessions concurrent) and NanoClaw's explicit lifecycle states + output-sent guard.

- Each session has a single-lane `asyncio.Lock` so turns never overlap.
- Each turn gets a fresh `CancelToken`; `stop()` trips it and cancels the task.
- The permission gate emits `ask-permission` and awaits the user's response
  (delivered from the WS read loop, which runs as a separate task).
- Events are broadcast to all subscribers of the session (multi-tab safe).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Optional

from core import config, permissions
from core.agent import turn as agent_turn
from core.runtime import CancelToken
from core.schemas import event, new_id


@dataclass
class SessionState:
    id: str
    status: str = "idle"  # idle|thinking|streaming|awaiting_permission|cancelling
    lane: asyncio.Lock = field(default_factory=asyncio.Lock)
    busy: bool = False
    cancel: Optional[CancelToken] = None
    current_task: Optional[asyncio.Task] = None
    subscribers: set = field(default_factory=set)
    pending_permissions: dict[str, asyncio.Future] = field(default_factory=dict)
    output_sent: bool = False


class SessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionState] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ #
    def get_or_create(self, session_id: str) -> SessionState:
        s = self._sessions.get(session_id)
        if s is None:
            s = SessionState(id=session_id)
            self._sessions[session_id] = s
        return s

    def get(self, session_id: str) -> Optional[SessionState]:
        return self._sessions.get(session_id)

    def all_sessions(self) -> list[SessionState]:
        return list(self._sessions.values())

    # ------------------------------------------------------------------ #
    # Subscriptions
    # ------------------------------------------------------------------ #
    def subscribe(self, session_id: str, ws: Any) -> None:
        self.get_or_create(session_id).subscribers.add(ws)

    def unsubscribe(self, session_id: str, ws: Any) -> None:
        s = self._sessions.get(session_id)
        if s and ws in s.subscribers:
            s.subscribers.discard(ws)

    async def _broadcast(self, session: SessionState, frame: dict) -> None:
        dead = []
        for ws in list(session.subscribers):
            try:
                await ws.send_json(frame)
            except Exception:
                dead.append(ws)
        for ws in dead:
            session.subscribers.discard(ws)

    def _emitter(self, session: SessionState):
        async def emit(name: str, payload: dict) -> None:
            await self._broadcast(session, event(name, **payload))

        return emit

    async def emit_to(self, session_id: str, name: str, payload: dict) -> None:
        """Broadcast a one-off event to all subscribers of a session."""
        session = self.get_or_create(session_id)
        await self._broadcast(session, event(name, **payload))

    # ------------------------------------------------------------------ #
    # Permission gate
    # ------------------------------------------------------------------ #
    def _permission_checker(self, session: SessionState, emit):
        async def check(tool_name: str, spec: Any, args: dict) -> bool:
            policy = permissions.policy_for(tool_name, spec)
            if policy == "auto":
                return True
            if policy == "deny":
                await emit("permission_denied", {"tool": tool_name, "reason": "policy"})
                return False

            # ask
            req_id = new_id("perm")
            loop = asyncio.get_running_loop()
            fut: asyncio.Future = loop.create_future()
            session.pending_permissions[req_id] = fut
            prev_status = session.status
            session.status = "awaiting_permission"
            await emit(
                "ask-permission",
                {"id": req_id, "tool": tool_name, "arguments": args, "policy": policy},
            )
            try:
                allowed = await asyncio.wait_for(fut, timeout=180)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                allowed = False
            finally:
                session.pending_permissions.pop(req_id, None)
                session.status = prev_status
            return bool(allowed)

        return check

    def resolve_permission(self, session_id: str, req_id: str, allow: bool) -> bool:
        s = self._sessions.get(session_id)
        if not s:
            return False
        fut = s.pending_permissions.get(req_id)
        if fut and not fut.done():
            fut.set_result(allow)
            return True
        return False

    # ------------------------------------------------------------------ #
    # Running turns
    # ------------------------------------------------------------------ #
    async def submit(
        self,
        session_id: str,
        user_input: str,
        *,
        streaming: bool,
        images: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        session = self.get_or_create(session_id)
        on_busy = config.agent().get("on_busy", "reject")

        if session.busy:
            if on_busy == "reject":
                return {"ok": False, "busy": True, "error": "A turn is already running."}
            if on_busy == "interrupt":
                await self.stop(session_id)
                # fall through; the lane lock serializes the takeover.
            # "queue" -> fall through; lane lock serializes.

        if streaming:
            task = asyncio.create_task(
                self._run(session, user_input, images), name=f"turn:{session_id}"
            )
            session.current_task = task
            return {"ok": True, "accepted": True}

        return await self._run(session, user_input, images)

    async def _run(
        self, session: SessionState, user_input: str, images: Optional[list[str]]
    ) -> dict[str, Any]:
        async with session.lane:
            session.busy = True
            session.status = "thinking"
            session.output_sent = False
            session.cancel = CancelToken()
            emit = self._emitter(session)
            permission_check = self._permission_checker(session, emit)
            try:
                result = await agent_turn.run_turn(
                    session_id=session.id,
                    user_input=user_input,
                    cancel=session.cancel,
                    emit=emit,
                    permission_check=permission_check,
                    images=images,
                )
                if not session.output_sent:
                    session.output_sent = True
                    await emit("final", result)
                return result
            except asyncio.CancelledError:
                result = {
                    "ok": True,
                    "cancelled": True,
                    "response": "",
                    "route": "local_general",
                    "tools_used": [],
                    "attachments": [],
                }
                if not session.output_sent:
                    session.output_sent = True
                    await emit("cancelled", {"reason": "stopped"})
                return result
            except Exception as exc:
                await emit("error", {"message": str(exc)})
                return {"ok": False, "error": str(exc), "response": ""}
            finally:
                session.busy = False
                session.status = "idle"
                session.current_task = None
                session.cancel = None

    # ------------------------------------------------------------------ #
    # Cancellation
    # ------------------------------------------------------------------ #
    async def stop(self, session_id: str) -> dict[str, Any]:
        session = self._sessions.get(session_id)
        if not session or not session.busy:
            return {"ok": True, "idle": True}
        session.status = "cancelling"
        if session.cancel:
            session.cancel.set()
        # Fail any pending permission prompt.
        for fut in list(session.pending_permissions.values()):
            if not fut.done():
                fut.set_result(False)
        task = session.current_task
        if task and not task.done():
            task.cancel()
        return {"ok": True, "stopping": True}

    async def clear_history(self, session_id: str) -> dict[str, Any]:
        from core.memory import store as memory

        await self.stop(session_id)
        memory.clear(session_id)
        return {"ok": True, "cleared": True}

    async def shutdown(self) -> None:
        for session in list(self._sessions.values()):
            if session.cancel:
                session.cancel.set()
            if session.current_task and not session.current_task.done():
                session.current_task.cancel()
        await asyncio.sleep(0)


# Singleton
manager = SessionManager()
