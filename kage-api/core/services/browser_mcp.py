"""Prefer protocol Playwright MCP over the legacy Flask :5000 browser.

No domain-specific shortcuts — the query is used as a URL when it looks like one,
otherwise as a generic web search query. For person/faculty look-ups, after the
SERP snapshot we try to open the best official profile link so the model reads
the real name instead of guessing from titles.
"""

from __future__ import annotations

import re
from typing import Optional
from urllib.parse import quote_plus, unquote, urlparse

from core.tools.base import ToolContext
from core.tools.registry import registry

_PERSON_Q = re.compile(
    r"\b(sir|madam|faculty|professor|lecturer|teacher|who\s+is|profile)\b",
    re.I,
)
_URL_RE = re.compile(
    r"""(?P<url>https?://[^\s\]\)\"'<>]+)""",
    re.I,
)
_PROFILE_HINTS = (
    "faculty_profile",
    "faculty-profile",
    "/faculty/",
    "/about/people/",
    "people/",
    "profile",
)
_VERIFY_NOTE = (
    "\n\n---\n"
    "VERIFICATION RULES (follow strictly):\n"
    "- Do NOT invent or expand initials/nicknames into a full name unless that "
    "exact full name appears on an opened page (e.g. a faculty profile).\n"
    "- Search-result titles alone are unreliable for people. Prefer the official "
    "profile page text.\n"
    "- If several people could match, list the candidates with links and say you "
    "are unsure — do not pick one confidently.\n"
)


def playwright_mcp_connected() -> bool:
    try:
        return bool(_find_mcp_tool("browser_navigate"))
    except Exception:
        return False


def _find_mcp_tool(*suffixes: str) -> Optional[str]:
    """Return full registry name like mcp__playwright__browser_navigate."""
    preferred: list[str] = []
    other: list[str] = []
    for name in (s.name for s in registry.all_specs()):
        if not name.startswith("mcp__"):
            continue
        short = name.split("__")[-1]
        if short not in suffixes:
            continue
        if "__playwright__" in name:
            preferred.append(name)
        else:
            other.append(name)
    return (preferred or other or [None])[0]


def _target_url(query: str) -> str:
    q = (query or "").strip()
    if re_is_url(q):
        return q if "://" in q else f"https://{q}"
    return f"https://www.google.com/search?q={quote_plus(q)}"


def re_is_url(text: str) -> bool:
    t = (text or "").strip().lower()
    if t.startswith("http://") or t.startswith("https://"):
        return True
    if " " not in t and "." in t and not t.startswith("."):
        host = t.split("/", 1)[0]
        return "." in host and all(c.isalnum() or c in ".-" for c in host)
    return False


def _looks_like_person_query(query: str) -> bool:
    q = (query or "").strip()
    if not q or re_is_url(q):
        return False
    if _PERSON_Q.search(q):
        return True
    # Short token queries like "rak bracu" / "RAK CSE"
    tokens = [t for t in re.split(r"\s+", q) if t]
    if 1 <= len(tokens) <= 5 and any(len(t) <= 4 for t in tokens):
        return True
    return False


def _query_tokens(query: str) -> list[str]:
    return [
        t.lower()
        for t in re.split(r"[^a-zA-Z0-9]+", query or "")
        if len(t) >= 2
    ]


def _score_profile_url(url: str, context: str, tokens: list[str]) -> int:
    u = (url or "").lower()
    ctx = (context or "").lower()
    if any(bad in u for bad in ("youtube.com", "youtu.be", "facebook.com", "instagram.com")):
        return -100
    score = 0
    for hint in _PROFILE_HINTS:
        if hint in u:
            score += 8
    if "bracu" in u or "brac.ac" in u:
        score += 5
    if "cse" in u:
        score += 3

    path = (urlparse(u).path or "").lower()
    segments = [s for s in re.split(r"[/\-_]+", path) if s]

    for tok in tokens:
        # Strong signal: initials in brackets on the SAME line/context, e.g. [RAK]
        if len(tok) <= 4 and f"[{tok}]" in ctx:
            score += 25
        # Exact path segment match (not "rak" inside "rakin")
        if tok in segments:
            score += 6
        elif len(tok) <= 4:
            # Penalize prefix-of-longer-name matches (rak ⊂ rakin)
            if any(seg.startswith(tok) and len(seg) > len(tok) for seg in segments):
                score -= 8
        else:
            if tok in u or tok in unquote(u):
                score += 2
        # Whole-word-ish presence in link text
        if re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", ctx):
            score += 2

    if path.count("/") >= 2 and "search" not in u:
        score += 1
    return score


def _pick_profile_url(snapshot: str, query: str) -> Optional[str]:
    """Best-effort: pick an official profile URL from a SERP/accessibility snapshot."""
    if not snapshot:
        return None
    tokens = _query_tokens(query)
    best: tuple[int, str] | None = None
    # Score each line separately so cues like [RAK] don't leak to the next link.
    for line in snapshot.splitlines():
        for m in _URL_RE.finditer(line):
            url = m.group("url").rstrip(").,;]'\"")
            score = _score_profile_url(url, line, tokens)
            if score < 10:
                continue
            if best is None or score > best[0]:
                best = (score, url)
    return best[1] if best else None


async def mcp_browser_search(query: str, ctx: ToolContext) -> tuple[bool, str, str]:
    """Run navigate + snapshot via Playwright MCP. Returns (ok, tool_name, content)."""
    nav = _find_mcp_tool("browser_navigate")
    snap = _find_mcp_tool("browser_snapshot")
    if not nav:
        return False, "", "Playwright MCP is not connected (no browser_navigate tool)."

    url = _target_url(query)
    nav_res = await registry.execute(nav, {"url": url}, ctx, call_id="mcp-browser-nav")
    parts = [f"Navigated via {nav} → {url}", (nav_res.content or "").strip()]

    tool_used = nav
    snap_text = ""
    if snap:
        snap_res = await registry.execute(snap, {}, ctx, call_id="mcp-browser-snap")
        snap_text = (snap_res.content or "").strip()
        parts.append(snap_text)
        tool_used = f"{nav}+{snap}"

    # Person look-ups: open the best faculty/profile hit so we read the real name.
    if _looks_like_person_query(query) and snap_text and snap:
        profile = _pick_profile_url(snap_text, query)
        if profile and profile.rstrip("/") != url.rstrip("/"):
            parts.append(f"Opening likely profile for verification → {profile}")
            nav2 = await registry.execute(
                nav, {"url": profile}, ctx, call_id="mcp-browser-nav-profile"
            )
            parts.append((nav2.content or "").strip())
            snap2 = await registry.execute(
                snap, {}, ctx, call_id="mcp-browser-snap-profile"
            )
            parts.append((snap2.content or "").strip())
            tool_used = f"{tool_used}+profile"
            parts.append(
                "Profile page opened above — use the name and title shown THERE, "
                "not a guess from the search results list."
            )

    if _looks_like_person_query(query):
        parts.append(_VERIFY_NOTE.strip())

    content = "\n\n".join(p for p in parts if p)
    ok = nav_res.ok and bool(content.strip())
    return ok, tool_used, content or "Playwright MCP returned empty content."


async def browser_search_smart(query: str, ctx: ToolContext) -> tuple[str, str]:
    """Prefer Playwright MCP; fall back to Flask only if MCP tools are absent."""
    if not _find_mcp_tool("browser_navigate"):
        try:
            from core.mcp import manager as mcp_manager

            await mcp_manager.add_server(
                {
                    "name": "playwright",
                    "transport": "stdio",
                    "command": "npx",
                    "args": ["-y", "@playwright/mcp@latest"],
                    "enabled": True,
                }
            )
        except Exception as exc:
            return (
                "mcp_playwright",
                f"Playwright MCP is not connected ({exc}). "
                "Open Models → MCP → Store and Install Playwright, then retry.",
            )

    if playwright_mcp_connected() or _find_mcp_tool("browser_navigate"):
        ok, tool, content = await mcp_browser_search(query, ctx)
        if ok:
            return tool or "mcp__playwright__browser_navigate", content
        return tool or "mcp_playwright", content

    from core.tools.builtin import _browser_search_flask_only

    return "browser_search", _browser_search_flask_only({"query": query}, ctx)
