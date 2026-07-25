"""Turn orchestration: thin router -> context -> ReAct loop -> persist.

Emits StreamEvents throughout so the web UI can render the live agent flow. Works
for both the streaming WS path and the non-streaming REST path (with a no-op emit).

Tool choice is left to the ReAct model over the live catalog — no keyword/domain
prefill for browser or MCP products.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Optional

from core import prompts
from core.agent import context, loop, router
from core.llm import registry as llm_registry
from core.memory import store as memory
from core.runtime import CancelToken

EmitFn = Callable[[str, dict], Awaitable[None]]
PermissionFn = Callable[[str, Any, dict], Awaitable[bool]]

_VISION_ERROR_MARKERS = (
    "camera error",
    "error analyzing image",
    "error: image file",
    "not found",
    "analysis unavailable",
    "timed out",
    "no response received",
    "ollama not available",
)


def _looks_like_vision_error(text: str) -> bool:
    """True when the VLM prefill failed (no usable observation to synthesize)."""
    low = (text or "").strip().lower()
    if not low:
        return True
    return any(marker in low for marker in _VISION_ERROR_MARKERS)


async def _noop_emit(_name: str, _payload: dict) -> None:
    return None


async def run_turn(
    *,
    session_id: str,
    user_input: str,
    cancel: Optional[CancelToken] = None,
    emit: Optional[EmitFn] = None,
    permission_check: Optional[PermissionFn] = None,
    images: Optional[list[str]] = None,
) -> dict[str, Any]:
    emit = emit or _noop_emit
    cancel = cancel or CancelToken()

    memory.ensure_session(session_id)
    memory.append(session_id, "user", user_input, meta={"role": "user"})

    # Layer 1 — thin advisory routing.
    decision = await router.decide(user_input, cancel=cancel)
    route = decision.route
    await emit(
        "route",
        {"route": route, "reason": decision.reasoning, "model_hint": decision.model_hint},
    )

    if decision.model_hint == "vision" or route == "visual_vlm":
        kind = "vision"
    elif route == "guarded_health" or decision.model_hint == "medical":
        kind = "medical"
    else:
        kind = "main"
    provider, model, provider_name = llm_registry.resolve_task(kind, route=route)
    await emit(
        "status",
        {"message": f"using {provider_name} · {model}", "provider": provider_name, "model": model},
    )

    messages = context.build_messages(session_id, user_input, route, images=images)

    # Visual route: capture + analyze before the LLM answers so we never get a
    # "I don't have eyes" refusal when the model skips tools or can't call them.
    vision_prefill: Optional[str] = None
    if route == "visual_vlm":
        try:
            from core.tools.base import ToolContext
            from core.tools.registry import registry

            await emit("status", {"message": "looking through the camera…"})
            await emit(
                "tool_start",
                {
                    "id": "vision-prefill",
                    "name": "take_and_analyze_photo",
                    "arguments": {"prompt": user_input},
                },
            )
            ctx = ToolContext(session_id=session_id, route=route, cancel=cancel, emit=emit)
            # Give the VLM a firm description instruction (plus the user's phrasing
            # for context) so it never returns a generic "I can't see" refusal.
            vlm_prompt = (
                f"{(user_input or '').strip()}\n\n"
                "Describe in detail exactly what is visible in this photo."
            ).strip()
            pre = await registry.execute(
                "take_and_analyze_photo",
                {"prompt": vlm_prompt},
                ctx,
                call_id="vision-prefill",
            )
            vision_prefill = (pre.content or "").strip()
            await emit(
                "tool_result",
                {
                    "id": "vision-prefill",
                    "name": "take_and_analyze_photo",
                    "ok": pre.ok,
                    "content": (vision_prefill or "")[:4000],
                    "attachments": pre.attachments or [],
                },
            )
            if vision_prefill and messages and messages[0].role == "system":
                messages[0].content = (
                    f"{messages[0].content}\n\n"
                    "## Live camera observation (already captured — use this; do not refuse vision)\n"
                    f"{vision_prefill}"
                )
                # The image is now described in text. Synthesize the final reply
                # with the MAIN model (a real instruction-follower) instead of the
                # raw VLM, which tends to emit "I can't see images" on text-only
                # turns and ignore the observation above.
                if not _looks_like_vision_error(vision_prefill):
                    provider, model, provider_name = llm_registry.resolve_task(
                        "main", route=route
                    )
                    await emit(
                        "status",
                        {
                            "message": f"describing with {provider_name} · {model}",
                            "provider": provider_name,
                            "model": model,
                        },
                    )
        except Exception as exc:
            await emit("status", {"message": f"camera look failed: {exc}"})

    # Layer 2 — the agent (tool choice is model-driven over the live catalog).
    result = await loop.run_react(
        session_id=session_id,
        route=route,
        provider=provider,
        model=model,
        messages=messages,
        cancel=cancel,
        emit=emit,
        permission_check=permission_check,
    )

    disclaimer = prompts.HEALTH_DISCLAIMER if route == "guarded_health" else None
    response = (result.get("response") or "").strip()
    tools_used = list(result.get("tools_used") or [])
    attachments = list(result.get("attachments") or [])
    if vision_prefill and "take_and_analyze_photo" not in tools_used:
        tools_used = ["take_and_analyze_photo", *tools_used]

    # Environmental grounding guard (EGF): verify stated sensor values against the
    # actual reading. If we got no reading but the reply asserts numbers, replace
    # it with an honest "I couldn't get a reading". Never surface fabricated values.
    if route == "environmental" or "get_sensors" in tools_used:
        try:
            from core.agent import grounding

            snapshot = grounding.snapshot_from_attachments(attachments)
            if not snapshot:
                snapshot = grounding.current_snapshot()
            safe, corrected, verdict = grounding.enforce(response, snapshot)
            if corrected:
                response = safe
                await emit(
                    "status",
                    {"message": "grounding guard: withheld unverified sensor values"},
                )
            grounding.log_record("kage", snapshot, response, verdict)
            # The snapshot attachment is internal — don't leak it to the UI.
            attachments = [a for a in attachments
                           if not (isinstance(a, dict) and a.get("type") == "sensor_snapshot")]
        except Exception:
            pass
    if disclaimer and response and disclaimer not in response:
        response = f"{response}\n\n_{disclaimer}_"

    if response and not result.get("cancelled"):
        memory.append(
            session_id,
            "assistant",
            response,
            meta={
                "route": route,
                "routeReason": decision.reasoning,
                "toolsUsed": tools_used,
                "disclaimer": disclaimer,
                "attachments": attachments,
            },
        )
        # ChatGPT-style: silently extract durable facts into long-term memory.
        # Short-term = this session's messages; long-term = global notes/facts.
        try:
            from core.memory.extractor import extract_and_persist

            mem = await extract_and_persist(
                user_input=user_input,
                assistant_response=response,
            )
            if mem.get("added"):
                await emit(
                    "status",
                    {"message": f"remembered {len(mem['added'])} fact(s)"},
                )
        except Exception:
            pass

    return {
        "ok": True,
        "response": response,
        "route": route,
        "route_reason": decision.reasoning,
        "model": model,
        "tools_used": tools_used,
        "attachments": attachments,
        "disclaimer": disclaimer,
        "cancelled": result.get("cancelled", False),
        "steps": result.get("steps", 0),
    }
