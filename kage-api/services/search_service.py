"""Web search for KAGE — Tavily-first (AI-optimized), fallbacks if unavailable."""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote, unquote, urlparse

import requests
from bs4 import BeautifulSoup

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

_SEARCH_PREFIX = re.compile(
    r"^(?:please\s+)?(?:"
    r"search(?:\s+(?:for|about|using))?"
    r"|earch(?:\s+(?:for|about))?"
    r"|serach(?:\s+(?:for|about))?"
    r"|look\s+up"
    r"|google"
    r"|find(?:\s+(?:info\s+)?(?:on|about))?"
    r"|research(?:\s+(?:on|about))?"
    r")\s+",
    re.IGNORECASE,
)

# Strip anywhere in the string (not just suffix)
_QUERY_NOISE = re.compile(
    r"\b(?:"
    r"use mcp|using mcp|with mcp|via mcp"
    r"|use real browser|using real browser|with real browser|in real browser"
    r"|real browser search|browser search|using browser|with browser"
    r"|(?:^|\s)(?:real\s+)?browser(?:\s|$)"
    r"|using tavily|via google|on google|using google"
    r")\b",
    re.IGNORECASE,
)

_SUBJECT_PATTERNS = (
    re.compile(r"(?:^|\b)(?:who is|who's)\s+(.+?)(?:\s*[.,;]|$|\s+(?:use|with|via)\b)", re.IGNORECASE),
    re.compile(r"(?:^|\b)(?:what is|what's)\s+(.+?)(?:\s*[.,;]|$|\s+(?:use|with|via)\b)", re.IGNORECASE),
    re.compile(
        r"(?:^|\b)(?:tell me about|info on|information on|information about)\s+(.+?)(?:\s*[.,;]|$|\s+(?:use|with|via)\b)",
        re.IGNORECASE,
    ),
)

_SEARCH_ANYWHERE = re.compile(
    r"\b(?:search|earch|serach)\s+(?:for|about)\s+\S",
    re.IGNORECASE,
)

_QUERY_NOISE_SUFFIX = re.compile(
    r"\s+(?:"
    r"(?:in|on|using|with|via|through)\s+(?:a\s+)?(?:real\s+)?(?:browser|google|chrome|the\s+web|tavily|mcp)"
    r"|(?:in|on)\s+google"
    r"|use mcp"
    r")\s*$",
    re.IGNORECASE,
)

_STOPWORDS = frozenset(
    {
        "in", "on", "the", "a", "an", "for", "about", "real", "browser",
        "google", "using", "with", "via", "search", "tavily",
    }
)

_JUNK_HOSTS = frozenset(
    {
        "facebook.com", "fb.com", "instagram.com", "tiktok.com", "pinterest.com",
        "browserstack.com", "browserling.com", "npmjs.com",
    }
)

_GOOGLE_BLOCK_HOSTS = frozenset(
    {
        "google.com", "google.com.bd", "gstatic.com", "youtube.com", "accounts.google.com",
    }
)

# Last Tavily answer (shown in formatted output)
_last_tavily_answer: str = ""
_last_search_intent: str = ""


def is_search_request(text: str) -> bool:
    lower = (text or "").lower().strip()
    if not lower:
        return False
    if _SEARCH_PREFIX.match(lower):
        return True
    if _SEARCH_ANYWHERE.search(lower):
        return True
    if re.match(r"^(?:look\s+up|google|research)\s+\S", lower):
        return True
    if re.match(r"^find(?:\s+(?:info\s+)?(?:on|about))?\s+\S", lower):
        return True
    return False


def _clean_subject(text: str) -> str:
    q = _QUERY_NOISE.sub(" ", text or "")
    q = re.sub(r"\b(?:real\s+)?browser\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"^(?:using|with|via)\s+", "", q, flags=re.IGNORECASE).strip()
    q = re.sub(r"\s+", " ", q).strip(" .,;")
    return q


def normalize_search_query(text: str) -> str:
    """
    Extract the actual search subject from chatty wrappers.
    'search using real browser who is onnesok. use mcp' → 'onnesok'
    """
    raw = (text or "").strip()
    if not raw:
        return ""

    for pat in _SUBJECT_PATTERNS:
        m = pat.search(raw)
        if m:
            subject = _clean_subject(m.group(1))
            if subject:
                return subject

    q = raw
    q = _SEARCH_PREFIX.sub("", q).strip()
    q = re.sub(r"^about\s+", "", q, flags=re.IGNORECASE).strip()
    q = _clean_subject(q)

    for pat in _SUBJECT_PATTERNS:
        m = pat.search(q)
        if m:
            subject = _clean_subject(m.group(1))
            if subject:
                return subject

    return q or raw


def wants_browser_search(text: str) -> bool:
    """User asked for MCP / real-browser search (not just Tavily)."""
    lower = (text or "").lower()
    return any(
        k in lower
        for k in (
            "real browser",
            "use mcp",
            "using mcp",
            "with mcp",
            "mcp search",
            "playwright",
            "browser search",
        )
    )


def _tavily_api_key() -> str:
    return (
        os.getenv("KAGE_TAVILY_API_KEY")
        or os.getenv("TAVILY_API_KEY")
        or ""
    ).strip()


def _query_tokens(query: str) -> list[str]:
    return [
        t for t in re.findall(r"\w+", query.lower())
        if t not in _STOPWORDS and len(t) >= 2
    ]


def _search_variants(query: str) -> list[str]:
    q = query.strip()
    if not q:
        return []
    return [q]


def _normalize_token(text: str) -> str:
    return re.sub(r"[\s._-]+", "", text.lower())


def _token_in_blob(token: str, blob: str) -> bool:
    return token in blob or _normalize_token(token) in _normalize_token(blob)


def _relevance_score(hit: dict[str, str], query: str) -> float:
    tokens = _query_tokens(query.strip().lower())
    if not tokens:
        return 0.2
    blob = " ".join(
        (hit.get("title") or "", hit.get("url") or "", hit.get("snippet") or "")
    ).lower()
    matched = sum(1 for t in tokens if _token_in_blob(t, blob))
    ratio = matched / len(tokens)
    if len(tokens) >= 2 and ratio < 0.6:
        return 0.05
    if ratio >= 1.0:
        return 1.0
    if ratio >= 0.8:
        return 0.85
    if ratio >= 0.6:
        return 0.55
    return 0.1


def _filter_hits(hits: list[dict[str, str]], query: str) -> list[dict[str, str]]:
    scored: list[tuple[float, dict[str, str]]] = []
    for hit in hits:
        host = urlparse(hit.get("url", "")).netloc.lower().removeprefix("www.")
        if any(host == h or host.endswith(f".{h}") for h in _JUNK_HOSTS):
            continue
        score = _relevance_score(hit, query)
        if score >= 0.45:
            scored.append((score, hit))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [hit for _, hit in scored]


def _tavily_search(query: str, max_results: int) -> tuple[list[dict[str, str]], str]:
    """Tavily — AI-optimized search (used by many LangChain / agent stacks)."""
    global _last_tavily_answer
    api_key = _tavily_api_key()
    if not api_key:
        return [], ""

    try:
        resp = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": api_key,
                "query": query,
                "search_depth": "basic",
                "max_results": max_results,
                "include_answer": False,
                "topic": "general",
            },
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        answer = str(data.get("answer") or "").strip()
        _last_tavily_answer = answer

        hits: list[dict[str, str]] = []
        for item in data.get("results", [])[:max_results]:
            url = (item.get("url") or "").strip()
            if not url.startswith("http"):
                continue
            hits.append(
                {
                    "title": (item.get("title") or "").strip(),
                    "url": url,
                    "snippet": (item.get("content") or "").strip(),
                    "source": "tavily",
                    "score": str(item.get("score", "")),
                }
            )
        return hits, answer
    except Exception:
        _last_tavily_answer = ""
        return [], ""


def _parse_google_html(html: str, max_results: int) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    hits: list[dict[str, str]] = []
    seen: set[str] = set()
    for selector in ("div.yuRUbf > a[href]", "div.g a[href]", "a[href^='/url?q=']"):
        for link in soup.select(selector):
            href = (link.get("href") or "").strip()
            if href.startswith("/url?q="):
                href = unquote(href.split("/url?q=")[1].split("&")[0])
            if not href.startswith("http"):
                continue
            host = urlparse(href).netloc.lower()
            if any(host == h or host.endswith(f".{h}") for h in _GOOGLE_BLOCK_HOSTS):
                continue
            if href in seen:
                continue
            title = link.get_text(" ", strip=True)
            parent = link.find_parent("div", class_="g") or link.find_parent("div")
            if parent:
                h3 = parent.select_one("h3")
                if h3:
                    h3_title = h3.get_text(" ", strip=True)
                    if h3_title and len(h3_title) > len(title):
                        title = h3_title
            if len(title) < 3 or title.lower() in {"read more", "more"}:
                continue
            seen.add(href)
            hits.append({"title": title, "url": href, "snippet": "", "source": "google"})
            if len(hits) >= max_results:
                return hits
    return hits


def _google_browser_search(query: str, max_results: int) -> list[dict[str, str]]:
    try:
        from botasaurus.browser import Driver, browser
    except ImportError:
        return []

    @browser(headless=True, block_images=True, user_agent=_USER_AGENT)
    def _run(driver: Driver, q: str) -> list[dict[str, str]]:
        driver.get(f"https://www.google.com/search?q={quote(q)}&hl=en&num={max_results}")
        driver.sleep(2.5)
        html = getattr(driver, "page_html", None) or ""
        return _parse_google_html(html, max_results) if html else []

    try:
        return _run(query) or []
    except Exception:
        return []


def _ddgs_text(query: str, max_results: int) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    try:
        from ddgs import DDGS
        for item in DDGS().text(query, max_results=max_results, region="wt-wt"):
            href = (item.get("href") or item.get("url") or "").strip()
            if href.startswith("http"):
                hits.append(
                    {
                        "title": (item.get("title") or "").strip(),
                        "url": href,
                        "snippet": (item.get("body") or item.get("snippet") or "").strip(),
                        "source": "ddgs",
                    }
                )
    except Exception:
        pass
    return hits


def _run_providers(query: str, max_results: int) -> list[dict[str, str]]:
    """Tavily first, then Google browser, then ddgs."""
    hits, _ = _tavily_search(query, max_results)
    if hits:
        return hits
    for fn in (_google_browser_search, _ddgs_text):
        try:
            raw = fn(query, max_results)
            if raw:
                return raw
        except Exception:
            continue
    return []


def search_web(query: str, max_results: int = 8) -> list[dict[str, str]]:
    query = normalize_search_query(query)
    if not query:
        return []
    for variant in _search_variants(query):
        raw = _run_providers(variant, max_results=max_results * 2)
        if _tavily_api_key() and raw and raw[0].get("source") == "tavily":
            return raw[:max_results]
        filtered = _filter_hits(raw, query)
        if filtered:
            return filtered[:max_results]
    return []


def fetch_page_content(url: str, max_chars: int = 2500) -> dict[str, Any]:
    if not url or not url.startswith("http"):
        return {"ok": False, "error": "Invalid URL", "source": None}
    try:
        response = requests.get(
            url,
            headers={"User-Agent": _USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
            timeout=15,
            allow_redirects=True,
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()
        text = re.sub(r"\s+", " ", soup.get_text(separator=" ", strip=True)).strip()[:max_chars]
        if len(text) >= 80:
            return {"ok": True, "text": text, "source": "http", "url": url}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "source": None, "url": url}
    return {"ok": False, "error": "Too little content", "source": None, "url": url}


def _format_hits(
    hits: list[dict[str, str]],
    query: str,
    *,
    intent: str = "",
    answer: str = "",
) -> str:
    if not hits and not answer:
        return (
            f"No relevant results for '{query}'. "
            "Try a more specific query."
        )

    engine = hits[0].get("source", "tavily") if hits else "tavily"
    lines: list[str] = []

    if intent:
        lines.append(f"**Understanding:** {intent}")
        lines.append("")

    if answer:
        lines.append("**Summary:**")
        lines.append(answer)
        lines.append("")

    lines.append(f"**Sources** ({engine}) for `{query}`:")
    lines.append("")

    for i, hit in enumerate(hits, 1):
        title = hit.get("title") or "Untitled"
        url = hit.get("url") or ""
        snippet = hit.get("snippet") or ""
        lines.append(f"{i}. **{title}**")
        if url:
            lines.append(f"   URL: {url}")
        if snippet:
            lines.append(f"   {snippet[:400]}")
        lines.append("")

    return "\n".join(lines).strip()


def search_web_comprehensive(
    query: str,
    max_results: int = 6,
    fetch_top_pages: int = 0,
    *,
    user_message: str | None = None,
    intent_data: dict[str, Any] | None = None,
) -> str:
    """
    Intent (optional/precomputed) → Tavily → Gemini summary.
    Pass intent_data from orchestrator to avoid duplicate intent LLM calls.
    """
    global _last_search_intent, _last_tavily_answer

    raw = (user_message or query or "").strip()

    if intent_data and intent_data.get("query"):
        search_query = str(intent_data["query"])
        intent_text = str(intent_data.get("intent") or f"Find: {search_query}")
    else:
        from services.search_intent_service import resolve_search_intent

        resolved = resolve_search_intent(raw or query)
        if not resolved.get("should_search"):
            search_query = normalize_search_query(query or raw)
            intent_text = f"Find information about: {search_query}"
        else:
            search_query = resolved["query"]
            intent_text = resolved["intent"]

    _last_search_intent = intent_text
    _last_tavily_answer = ""

    hits, tavily_answer = _tavily_search(search_query, max_results)
    if not hits:
        hits = search_web(search_query, max_results=max_results)

    from services.gemini_service import can_use_gemini, summarize_search_results

    summary = tavily_answer
    if can_use_gemini() and hits:
        summary = summarize_search_results(
            user_message=raw or search_query,
            intent=intent_text,
            search_query=search_query,
            hits=hits,
            tavily_answer=tavily_answer,
        )

    return _format_hits(
        hits,
        search_query,
        intent=intent_text,
        answer=summary,
    )


def search_list_links(query: str, max_links: int = 20) -> str:
    hits = search_web(query, max_results=max_links)
    if not hits:
        return f"No links found for: {normalize_search_query(query)}"
    lines = [f"Links for '{normalize_search_query(query)}':"]
    for i, hit in enumerate(hits, 1):
        lines.append(f"{i}. {hit.get('url', '')}")
    return "\n".join(lines)
