"""Search intent — fast rules first; Gemini only for ambiguous queries."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, TypedDict

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.gemini_service import can_use_gemini, gemini_json  # noqa: E402
from services.search_service import normalize_search_query  # noqa: E402
from services.turn_router import is_clear_search_query, needs_web_search  # noqa: E402

_INTENT_SYSTEM = """Extract web search intent. Return ONLY JSON:
{"should_search": true, "intent": "<one sentence>", "query": "<3-12 word search query>"}
Use the user's wording; expand only when needed for a clear search. Strip search/browser fluff from query."""


class SearchIntent(TypedDict):
    should_search: bool
    intent: str
    query: str
    original: str


def _parse_json(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        import json
        return json.loads(text)
    except Exception:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            import json
            return json.loads(match.group())
        except Exception:
            return None
    return None


def _rule_intent(user_message: str) -> SearchIntent:
    original = (user_message or "").strip()
    cleaned = normalize_search_query(original)
    query = cleaned

    if re.search(r"\bwho is\b|\bwho's\b", original, re.I):
        intent = f"Find information about who {query} is"
    elif re.search(r"\bwhat is\b|\bwhat's\b", original, re.I):
        intent = f"Find information about what {query} is"
    else:
        intent = f"Find information about: {query}"

    return {
        "should_search": bool(cleaned),
        "intent": intent,
        "query": query,
        "original": original,
    }


def _apply_parsed(parsed: dict[str, Any], fallback: SearchIntent) -> SearchIntent:
    query = str(parsed.get("query") or "").strip()
    intent = str(parsed.get("intent") or "").strip()
    if not bool(parsed.get("should_search", True)) or not query:
        return fallback
    query = normalize_search_query(query) or fallback["query"]
    return {
        "should_search": True,
        "intent": intent or fallback["intent"],
        "query": query,
        "original": fallback["original"],
    }


def resolve_search_intent(user_message: str, *, force_llm: bool = False) -> SearchIntent:
    """
    Resolve search intent once per turn.
    Clear queries → instant rules (no API).
    Ambiguous → Gemini (if online), else rules.
    """
    original = (user_message or "").strip()
    empty: SearchIntent = {
        "should_search": False,
        "intent": "",
        "query": "",
        "original": original,
    }
    if not original or not needs_web_search(original):
        return empty

    fallback = _rule_intent(original)

    if not force_llm and is_clear_search_query(original):
        return {**fallback, "should_search": True}

    if can_use_gemini():
        parsed = gemini_json(_INTENT_SYSTEM, original)
        if parsed:
            return _apply_parsed(parsed, fallback)

    return {**fallback, "should_search": True}
