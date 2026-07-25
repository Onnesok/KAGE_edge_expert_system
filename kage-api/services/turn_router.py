"""Fast turn routing — search, tools, chat (minimal LLM calls).

Design: CHAT is the default. Only route to web search when the user either
(a) explicitly asks to search/browse, or (b) clearly wants live/external data
the base model cannot answer reliably (jobs, prices, news, weather, dates...).
General knowledge questions ("who is X", "what is Y") stay in chat.
"""

from __future__ import annotations

import re
from typing import Any

_CHITCHAT = re.compile(
    r"^(?:hi|hello|hey|yo|sup|hiya|thanks|thank you|thx|ok|okay|k|yes|no|nope|yep"
    r"|bye|goodbye|good\s+(?:morning|afternoon|evening|night)|how are you|what'?s up)\b",
    re.IGNORECASE,
)

# Identity / personal / meta questions — NEVER search these.
_NO_SEARCH = re.compile(
    r"\b(?:"
    r"who are you|what are you|your name|who made you|who built you|who created you"
    r"|what can you do|what do you do|how do you work"
    r"|who am i|what'?s my name|my name is|what am i doing|what did i (?:say|ask)"
    r"|remember|forget|earlier you said"
    r")\b",
    re.IGNORECASE,
)

# Live / fresh / external data the base model cannot know reliably.
_LIVE_DATA = re.compile(
    r"\b(?:"
    r"latest|current|recent|nowadays|up\s*to\s*date|as of"
    r"|today|tonight|tomorrow|yesterday|this\s+(?:week|month|year|weekend)"
    r"|news|headlines?|breaking"
    r"|weather|forecast"
    r"|price|prices|cost of|how much (?:is|are|does)|stock|shares?|exchange rate|crypto"
    r"|score|scores|fixture|schedule|standings"
    r"|release date|when (?:is|does|will)\b"
    r"|hiring|vacanc(?:y|ies)|jobs?|positions?|openings?|apply|application|deadline"
    r"|admission|scholarship|internship|graduate (?:assistant|research)|research assistant"
    r"|202[4-9]|203\d"
    r")\b",
    re.IGNORECASE,
)


def needs_web_search(text: str) -> bool:
    """True only when the user clearly wants live web info (chat is default)."""
    from services.search_service import is_search_request, wants_browser_search

    t = (text or "").strip()
    if not t or _CHITCHAT.match(t):
        return False
    if _NO_SEARCH.search(t):
        return False
    if is_search_request(t) or wants_browser_search(t):
        return True
    if _LIVE_DATA.search(t):
        return True
    return False


def is_clear_search_query(text: str) -> bool:
    """Query already specific enough to skip the LLM intent step.

    Only reached after needs_web_search() is already True.
    """
    from services.search_service import normalize_search_query

    cleaned = normalize_search_query(text)
    if not cleaned:
        return False
    lower = cleaned.lower()
    if any(w in lower for w in ("browser", "mcp", "using real", "tavily")):
        return False
    words = cleaned.split()
    if len(words) >= 2:
        return True
    if len(cleaned) >= 3 and re.match(r"^[\w.-]+$", cleaned):
        return True
    return False


def extract_url(text: str) -> str | None:
    m = re.search(r"https?://[^\s<>\"']+", text)
    if m:
        return m.group(0).rstrip(".,)")
    m = re.search(
        r"(?:go to|open|navigate to|navigate mcp to|visit)\s+(?:the\s+)?([a-z0-9][-a-z0-9.]*\.[a-z]{2,}[^\s]*)",
        text,
        re.I,
    )
    if m:
        host = m.group(1).rstrip(".,)")
        return host if host.startswith("http") else f"https://{host}"
    return None


def detect_browser_tool(text: str) -> dict[str, Any] | None:
    """Route MCP / browser tool requests without LLM planner."""
    lower = (text or "").lower()
    url = extract_url(text)

    if any(p in lower for p in ("close browser", "close the browser")):
        tool = "playwright_close" if "mcp" in lower or "playwright" in lower else "real_close_browser"
        return {"tool": tool, "params": {}, "label": "Close browser"}

    if any(p in lower for p in ("browser snapshot", "page snapshot", "snapshot of the page")):
        return {"tool": "playwright_snapshot", "params": {}, "label": "Browser snapshot"}

    if "screenshot" in lower and "browser" in lower:
        return {"tool": "playwright_screenshot", "params": {}, "label": "Browser screenshot"}

    if any(p in lower for p in ("page content", "get content", "browser content")):
        return {"tool": "real_get_content", "params": {}, "label": "Get page content"}

    if url or any(
        p in lower
        for p in (
            "open browser",
            "navigate to",
            "navigate mcp",
            "go to ",
            "visit ",
            "open url",
            "playwright navigate",
        )
    ):
        if url:
            use_mcp = any(
                k in lower for k in ("mcp", "playwright", "browser control", "automate")
            )
            tool = "playwright_navigate" if use_mcp else "open_browser"
            return {"tool": tool, "params": {"url": url}, "label": f"Open {url}"}

    return None
