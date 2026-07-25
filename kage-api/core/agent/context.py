"""Context assembly — compose the system prompt and message list per turn.

Replaces keyword/phrase injection with a single composed prompt built from:
  base persona + route guidance + active skill instructions + MCP note
  + environment snapshot + per-session memory notes.
"""

from __future__ import annotations

from typing import Optional

from core import config, prompts
from core.memory import store as memory
from core.schemas import Message


def build_system_prompt(route: str) -> str:
    parts: list[str] = [prompts.BASE_PERSONA]

    persona_extra = (config.agent().get("persona") or "").strip()
    if persona_extra:
        parts.append(persona_extra)

    route_prompt = prompts.ROUTE_PROMPTS.get(route)
    if route_prompt:
        parts.append(f"Current focus ({route}): {route_prompt}")

    # Skill instruction fragments (NanoClaw-style composition).
    try:
        from core.skills import manager as skills_manager

        enabled = config.load().get("skills", {}).get("enabled")
        fragments = skills_manager.instructions_fragments(enabled)
        if fragments:
            parts.append("## Available Skills")
            for name, text in fragments:
                parts.append(f"### Skill: {name}\n{text}")
    except Exception:
        pass

    # MCP note — list connected tools + clear guidance for broken servers.
    try:
        from core.mcp import manager as mcp_manager
        from core.tools.registry import registry as tool_registry

        all_status = mcp_manager.status()
        connected = [s for s in all_status if s.get("connected")]
        disconnected = [
            s for s in all_status if not s.get("connected") and s.get("enabled", True)
        ]
        if connected:
            lines = [
                "## Connected MCP servers",
                "Use tools prefixed `mcp__<server>__<tool>` when they match the request. "
                "Never invent MCP results. If a tool fails with auth/setup errors, explain "
                "the fix to the user in plain language (API key, OAuth, install, restart).",
            ]
            for s in connected:
                prefix = f"mcp__{s['name']}__"
                tools = [
                    t.name for t in tool_registry.all_specs() if t.name.startswith(prefix)
                ]
                sample = ", ".join(tools[:16]) + ("…" if len(tools) > 16 else "")
                lines.append(
                    f"- **{s['name']}** ({len(tools)} tools): {sample or '(none listed)'}"
                )
            parts.append("\n".join(lines))
        if disconnected:
            lines = [
                "## MCP servers needing attention",
                "These are configured but NOT usable. If the user asks for them, explain "
                "what is wrong and how to fix it — do not pretend the tools work.",
            ]
            for s in disconnected:
                err = (s.get("error") or "not connected")[:200]
                hint = (s.get("hint") or "").strip()
                lines.append(f"- **{s['name']}**: {err}")
                if hint:
                    lines.append(f"  Fix: {hint[:400]}")
            parts.append("\n".join(lines))
    except Exception:
        pass

    # Environment snapshot — ONLY for the environmental route, and ONLY when the
    # hardware is actually connected (sensor_snapshot_text returns "" otherwise).
    # This prevents mock/demo numbers from leaking into every reply.
    if route == "environmental":
        try:
            from core.services.sensors import sensor_snapshot_text

            snap = sensor_snapshot_text()
            if snap:
                parts.append(snap)
            else:
                parts.append(
                    "Environment sensors are NOT currently connected, so no live "
                    "readings are available. If the user asks about the room's "
                    "temperature, humidity, or air quality, call get_sensors; if it "
                    "still returns nothing, tell them you couldn't get a reading "
                    "right now. Never state or estimate environmental numbers you "
                    "did not actually measure."
                )
        except Exception:
            pass

    return "\n\n".join(p for p in parts if p).strip()


def tools_disabled_note(route: str) -> str:
    """System note appended when the active model cannot call tools.

    Without this, a plain chat model role-plays tool use and fabricates live
    web/sensor/vision data. This forces honesty instead.
    """
    note = (
        "IMPORTANT: Tool calling is currently unavailable with the selected model. "
        "You CANNOT search the web, read sensors, take photos, or run any tool right now. "
        "Do NOT pretend to use a tool and do NOT invent live data, search results, "
        "sensor readings, prices, news, or citations. If the user asks for something "
        "that needs a tool, say plainly that you can't access it right now and suggest "
        "switching to a tool-capable model (e.g. Gemini or an OpenRouter model) in Settings."
    )
    if route in ("web_grounded", "environmental", "visual_vlm", "dashboard_control"):
        note += (
            f"\nThe user's request looks like it needs a live tool ({route}); "
            "be upfront that you cannot fulfil the live part right now."
        )
    return note


def build_messages(
    session_id: str,
    user_input: str,
    route: str,
    *,
    history_limit: int = 12,
    images: Optional[list[str]] = None,
) -> list[Message]:
    system = build_system_prompt(route)

    # Short-term = this session's notes + message history.
    # Long-term = global notes/facts injected every turn across sessions.
    notes = memory.notes_markdown(session_id).strip()
    longterm = memory.longterm_notes().strip()
    lt_facts = memory.longterm_facts()

    if notes or longterm or lt_facts:
        # A directive header so small local models actually USE these facts
        # instead of refusing with "I don't have access to your records".
        system += (
            "\n\n# WHAT YOU ALREADY KNOW ABOUT THIS USER"
            "\nThese are established facts. Answer personal questions (name, supervisor, "
            "friends, preferences) DIRECTLY from them. Do NOT claim you lack access."
        )
    if notes:
        system += (
            "\n\n## Session memory (this chat only — short-term)\n" + notes
        )
    if longterm:
        system += (
            "\n\n## Long-term memory (persists across all sessions)\n" + longterm
        )
    if lt_facts:
        import json as _json

        system += (
            "\n\n## Long-term facts (JSON, cross-session)\n```json\n"
            + _json.dumps(lt_facts, ensure_ascii=False, indent=2)
            + "\n```"
        )
    if not notes and not longterm and not lt_facts:
        system += (
            "\n\n## Local memory\n(empty) — for people/personal facts call `recall`; "
            "if still empty, ask the user and `remember`. Do not web_search for that. "
            "When the user teaches you something personal, call `remember` immediately."
        )

    messages: list[Message] = [Message(role="system", content=system)]
    messages.extend(memory.history(session_id, limit=history_limit))
    messages.append(Message(role="user", content=user_input, images=images or []))
    return messages
