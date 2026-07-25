"""Gemini helpers for search intent + summarization (when internet + API key available)."""

from __future__ import annotations

import json
import os
import re
import socket
from typing import Any


def is_internet_available() -> bool:
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=3)
        return True
    except OSError:
        return False


def _api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def _model_name() -> str:
    return (
        os.getenv("GEMINI_WEB_MODEL")
        or os.getenv("GEMINI_TEXT_MODEL")
        or "gemini-2.0-flash"
    )


def can_use_gemini() -> bool:
    if not is_internet_available() or not _api_key():
        return False
    try:
        import google.generativeai  # noqa: F401
        return True
    except ImportError:
        return False


def _parse_json(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            return None
    return None


def gemini_generate(
    *,
    system: str,
    user: str,
    json_mode: bool = False,
    temperature: float = 0.2,
) -> str:
    if not can_use_gemini():
        return ""

    import google.generativeai as genai

    genai.configure(api_key=_api_key())
    model_name = _model_name()

    prompt = f"{system.strip()}\n\n{user.strip()}".strip()
    generation_config: dict[str, Any] = {"temperature": temperature}
    if json_mode:
        generation_config["response_mime_type"] = "application/json"

    model = genai.GenerativeModel(model_name)
    resp = model.generate_content(prompt, generation_config=generation_config)
    return (getattr(resp, "text", None) or "").strip()


def gemini_json(system: str, user: str) -> dict[str, Any] | None:
    text = gemini_generate(system=system, user=user, json_mode=True, temperature=0)
    if not text:
        text = gemini_generate(system=system, user=user, json_mode=False, temperature=0)
    return _parse_json(text)


def summarize_search_results(
    *,
    user_message: str,
    intent: str,
    search_query: str,
    hits: list[dict[str, str]],
    tavily_answer: str = "",
) -> str:
    """Summarize Tavily/web hits with Gemini for a caregiver-friendly answer."""
    if not can_use_gemini() or not hits:
        return tavily_answer

    source_lines: list[str] = []
    for i, hit in enumerate(hits[:8], 1):
        title = hit.get("title") or "Untitled"
        url = hit.get("url") or ""
        snippet = (hit.get("snippet") or "")[:500]
        source_lines.append(f"{i}. {title}\n   URL: {url}\n   {snippet}")

    sources_block = "\n".join(source_lines)
    tavily_block = f"\nTavily draft answer:\n{tavily_answer}\n" if tavily_answer else ""

    system = """You are KAGE — a clear, accurate assistant.
Summarize web search results for the user. Rules:
- Answer what they actually asked; be factual and specific.
- Use short paragraphs or bullets; 150-350 words max.
- Mention key names, dates, numbers, and URLs when helpful.
- Do NOT mention Tavily, Gemini, or internal tools.
- If results are unclear, say so honestly."""

    user = f"""User message: {user_message}
Search intent: {intent}
Search query used: {search_query}
{tavily_block}
Sources:
{sources_block}

Write the summary:"""

    summary = gemini_generate(system=system, user=user, temperature=0.3)
    return summary or tavily_answer
