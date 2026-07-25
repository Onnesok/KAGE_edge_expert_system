"""Layer 2 — the LLM-driven ReAct tool-calling loop.

The capable model receives the FULL tool catalog and decides, each step, whether
to answer or call tools. Tool use is native function-calling — never triggered by
us pattern-matching the user text. Cancellation is cooperative and checkpointed
(before each step, between tokens, before/after each tool). A permission gate runs
before every tool execution.
"""

from __future__ import annotations

import time
from typing import Any, Awaitable, Callable, Optional

from core import config
from core.llm.base import LLMProvider
from core.runtime import CancelToken, stream_blocking
from core.schemas import LLMEvent, Message, ToolCall, event
from core.tools.base import ToolContext
from core.tools.registry import registry

# emit(event_name, payload) -> awaitable
EmitFn = Callable[[str, dict], Awaitable[None]]
# permission_check(tool_name, spec, args) -> awaitable[bool]
PermissionFn = Callable[[str, Any, dict], Awaitable[bool]]


async def _noop_emit(_name: str, _payload: dict) -> None:
    return None


async def _allow_all(_name: str, _spec: Any, _args: dict) -> bool:
    return True


def _apply_tools_disabled_note(messages: list[Message], route: str) -> None:
    """Fold an honesty note into the system prompt so a tool-less model does not
    fabricate tool use or live data."""
    from core.agent.context import tools_disabled_note

    note = tools_disabled_note(route)
    if messages and messages[0].role == "system":
        if "Tool calling is currently unavailable" not in (messages[0].content or ""):
            messages[0].content = f"{messages[0].content}\n\n{note}"
    else:
        messages.insert(0, Message(role="system", content=note))


async def run_react(
    *,
    session_id: str,
    route: str,
    provider: LLMProvider,
    model: str,
    messages: list[Message],
    cancel: Optional[CancelToken] = None,
    emit: Optional[EmitFn] = None,
    permission_check: Optional[PermissionFn] = None,
) -> dict[str, Any]:
    emit = emit or _noop_emit
    permission_check = permission_check or _allow_all
    cancel = cancel or CancelToken()

    agent_cfg = config.agent()
    max_steps = int(agent_cfg.get("max_steps", 8))
    step_timeout = float(agent_cfg.get("step_timeout", 120))

    tools = registry.specs_for_agent()
    spec_by_name = {s.name: s for s in tools}

    final_text = ""
    tools_used: list[str] = []
    attachments: list[dict] = []
    cancelled = False
    step = 0

    # Proactively check whether this model can call tools. Local models often
    # can't; skipping the doomed tool round-trip avoids a wasted 400 and lets us
    # tell the model up-front to stay honest instead of fabricating tool output.
    tools_enabled = bool(tools)
    if tools_enabled:
        try:
            tools_enabled = provider.supports_tools(model)
        except Exception:
            tools_enabled = True
    if not tools_enabled:
        _apply_tools_disabled_note(messages, route)

    await emit("stream_start", {"route": route})

    while step < max_steps:
        step += 1
        if cancel.is_set():
            cancelled = True
            break

        await emit("status", {"message": "thinking", "step": step})

        step_text = ""
        step_calls: list[ToolCall] = []
        error = ""
        deadline = time.time() + step_timeout
        active_tools = tools if tools_enabled else None

        def _make_gen():
            return provider.stream(
                messages, model=model, tools=active_tools, temperature=0.7, cancel=cancel
            )

        async for ev in stream_blocking(_make_gen, cancel):
            if cancel.is_set():
                cancelled = True
                break
            if time.time() > deadline:
                error = "step timed out"
                break
            assert isinstance(ev, LLMEvent)
            if ev.type == "text" and ev.text:
                step_text += ev.text
                await emit("token", {"text": ev.text})
            elif ev.type == "tool_calls":
                step_calls.extend(ev.tool_calls)
            elif ev.type == "error":
                error = ev.error
                break

        if cancelled:
            break

        if error:
            # Graceful degradation: many local models don't support native
            # tool-calling. Retry this turn as a plain chat without tools.
            low = error.lower()
            if tools_enabled and ("does not support tools" in low or "support tools" in low):
                tools_enabled = False
                step -= 1  # this step didn't count
                _apply_tools_disabled_note(messages, route)
                await emit(
                    "status",
                    {"message": "selected model can't use tools — answering honestly (switch model in Settings)"},
                )
                continue
            await emit("error", {"message": error})
            final_text = final_text or f"(model error: {error})"
            break

        # No tool calls -> this is the final answer.
        if not step_calls:
            final_text = step_text.strip()
            break

        # Record the assistant turn (text + tool calls) so the model has context.
        messages.append(
            Message(role="assistant", content=step_text, tool_calls=step_calls)
        )

        # Execute each requested tool through the permission gate.
        for call in step_calls:
            if cancel.is_set():
                cancelled = True
                break
            spec = spec_by_name.get(call.name)
            await emit(
                "tool_start",
                {"id": call.id, "name": call.name, "arguments": call.arguments},
            )

            allowed = await permission_check(call.name, spec, call.arguments)
            if not allowed:
                messages.append(
                    Message(
                        role="tool",
                        name=call.name,
                        tool_call_id=call.id,
                        content="Denied by user. Do not retry this action.",
                    )
                )
                await emit("tool_result", {"id": call.id, "name": call.name, "ok": False, "denied": True})
                continue

            ctx = ToolContext(session_id=session_id, route=route, cancel=cancel, emit=emit)
            result = await registry.execute(call.name, call.arguments, ctx, call_id=call.id)

            tools_used.append(call.name)
            if result.attachments:
                attachments.extend(result.attachments)

            messages.append(
                Message(
                    role="tool",
                    name=call.name,
                    tool_call_id=call.id,
                    content=result.content,
                )
            )
            await emit(
                "tool_result",
                {
                    "id": call.id,
                    "name": call.name,
                    "ok": result.ok,
                    "aborted": result.aborted,
                    "content": result.content[:4000],
                    "attachments": result.attachments,
                },
            )
            # Agentic iteration: failed tools must not end the turn early.
            if not result.ok and not result.aborted:
                messages.append(
                    Message(
                        role="system",
                        content=(
                            f"Tool `{call.name}` failed. Do not give up. "
                            "Try a different tool, refine arguments, open a more "
                            "specific page, or verify with another source before "
                            "your final answer."
                        ),
                    )
                )

        if cancelled:
            break
    else:
        # Loop exhausted max_steps without a final answer.
        if not final_text:
            final_text = (
                "I reached my step limit while working on this. "
                "Here's my best answer so far: " + (step_text or "").strip()
            ).strip()
        await emit("status", {"message": "step limit reached"})

    await emit(
        "stream_end",
        {
            "cancelled": cancelled,
            "tools_used": tools_used,
            "attachments": attachments,
        },
    )

    return {
        "response": final_text,
        "tools_used": tools_used,
        "attachments": attachments,
        "cancelled": cancelled,
        "steps": step,
    }
