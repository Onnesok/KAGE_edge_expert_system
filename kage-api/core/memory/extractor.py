"""Post-turn memory extraction — ChatGPT-style durable personalization.

After each successful turn, a cheap LLM pass extracts stable facts and merges
them into global long-term memory. Session chat history remains short-term.
"""

from __future__ import annotations

import json
import re
from typing import Any

from core.memory import store as memory

_EXTRACT_SYSTEM = """You extract durable personal memory for a companion AI.

Given the latest user message and assistant reply, return ONLY JSON:
{"notes":["..."],"facts":{"key":"value"}}

Include ONLY stable facts useful across future chats:
- User name, role, preferences, timezone, language
- People (who they are to the user), pets, places they live/work
- Ongoing projects, tools they use, stated likes/dislikes

Exclude:
- One-off task details, passwords, API keys, temporary URLs
- Things already listed in EXISTING_MEMORY (do not duplicate)
- Speculative guesses — only what the user clearly stated or confirmed

If nothing new and durable, return {"notes":[],"facts":{}}"""


def _parse_json_obj(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _norm_line(s: str) -> str:
    s = (s or "").strip().lstrip("-•* ").strip().lower()
    return re.sub(r"\s+", " ", s)


async def extract_and_persist(
    *,
    user_input: str,
    assistant_response: str,
    existing_notes: str | None = None,
) -> dict[str, Any]:
    """Extract durable facts and merge into long-term memory. Best-effort."""
    user_input = (user_input or "").strip()
    assistant_response = (assistant_response or "").strip()
    if not user_input or len(user_input) < 8:
        return {"ok": True, "added": [], "skipped": "too_short"}

    # Skip pure tool/command noise
    low = user_input.lower()
    if low.startswith(("/", "!")) and len(user_input) < 40:
        return {"ok": True, "added": [], "skipped": "command"}

    existing = existing_notes if existing_notes is not None else memory.longterm_notes()
    existing_facts = memory.longterm_facts()

    prompt = (
        f"EXISTING_MEMORY:\n{(existing or '(empty)')[:3000]}\n\n"
        f"EXISTING_FACTS:\n{json.dumps(existing_facts, ensure_ascii=False)[:1500]}\n\n"
        f"USER:\n{user_input[:2000]}\n\n"
        f"ASSISTANT:\n{assistant_response[:2000]}\n"
    )

    try:
        import asyncio

        from core.llm import registry as llm_registry
        from core.schemas import Message

        provider, model, _ = llm_registry.resolve_task("router")
        msgs = [
            Message(role="system", content=_EXTRACT_SYSTEM),
            Message(role="user", content=prompt),
        ]
        text = await asyncio.to_thread(
            lambda: provider.complete(msgs, model=model, temperature=0.0),
        )
        data = _parse_json_obj(str(text or ""))
    except Exception as exc:
        return {"ok": False, "error": str(exc), "added": []}

    notes_in = data.get("notes") or []
    facts_in = data.get("facts") if isinstance(data.get("facts"), dict) else {}
    if not isinstance(notes_in, list):
        notes_in = []

    existing_norms = {_norm_line(ln) for ln in (existing or "").splitlines() if ln.strip()}
    added: list[str] = []
    for n in notes_in:
        note = str(n or "").strip()
        if not note or len(note) < 4:
            continue
        if _norm_line(note) in existing_norms:
            continue
        # Avoid near-duplicates already present as substrings
        if any(_norm_line(note) in e or e in _norm_line(note) for e in existing_norms if e):
            continue
        memory.append_longterm_note(note)
        existing_norms.add(_norm_line(note))
        added.append(note)

    if facts_in:
        merged = dict(existing_facts)
        changed = False
        for k, v in facts_in.items():
            key = str(k).strip()[:64]
            if not key:
                continue
            val = v if isinstance(v, (str, int, float, bool)) else str(v)
            if merged.get(key) != val:
                merged[key] = val
                changed = True
        if changed:
            memory.set_longterm_facts(merged)

    return {"ok": True, "added": added, "facts_updated": bool(facts_in)}
