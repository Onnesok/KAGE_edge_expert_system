"""MCP / Skills marketplace — curated shelf + optional Smithery registry proxy."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import requests
from fastapi import APIRouter

from core import config
from core.mcp import manager as mcp_manager
from core.skills import manager as skills_manager

router = APIRouter()

SMITHERY_API = "https://api.smithery.ai"
SMITHERY_SERVER = "https://server.smithery.ai"

# Featured MCP servers — one-click remote install via Smithery gateway URLs.
FEATURED_MCP: list[dict[str, Any]] = [
    {
        "qualifiedName": "perplexity",
        "displayName": "Perplexity",
        "description": "AI-powered web search and answers via Perplexity.",
        "url": f"{SMITHERY_SERVER}/perplexity",
        "tags": ["search", "web"],
        "icon": "🔍",
    },
    {
        "qualifiedName": "playwright",
        "displayName": "Playwright",
        "description": "Official Microsoft Playwright MCP — local browser automation (navigate, click, snapshot).",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@playwright/mcp@latest"],
        "tags": ["browser", "automation"],
        "icon": "🎭",
    },
    {
        "qualifiedName": "gmail",
        "displayName": "Gmail",
        "description": "Gmail MCP via Smithery — draft/send email. Needs SMITHERY_API_KEY and Smithery OAuth for Gmail.",
        "url": "https://server.smithery.ai/gmail/mcp",
        "tags": ["email", "gmail"],
        "icon": "✉️",
    },
    {
        "qualifiedName": "firecrawl",
        "displayName": "Firecrawl",
        "description": "Crawl and extract clean markdown from any website.",
        "url": f"{SMITHERY_SERVER}/firecrawl",
        "tags": ["crawl", "web"],
        "icon": "🔥",
    },
    {
        "qualifiedName": "chrome-devtools",
        "displayName": "Chrome DevTools",
        "description": "Control Chrome via DevTools Protocol for debugging and automation.",
        "url": f"{SMITHERY_SERVER}/chrome-devtools",
        "tags": ["browser", "chrome"],
        "icon": "🌐",
    },
    {
        "qualifiedName": "browserbase",
        "displayName": "Browserbase",
        "description": "Cloud browser sessions for agents — screenshots, navigation, parallel runs.",
        "url": f"{SMITHERY_SERVER}/browserbase",
        "tags": ["browser", "cloud"],
        "icon": "☁️",
    },
    {
        "qualifiedName": "exa",
        "displayName": "Exa Search",
        "description": "Fast intelligent web search and crawling for libraries and APIs.",
        "url": f"{SMITHERY_SERVER}/exa",
        "tags": ["search"],
        "icon": "⚡",
    },
    {
        "qualifiedName": "context7",
        "displayName": "Context7",
        "description": "Up-to-date, version-specific docs and code examples in your prompts.",
        "url": f"{SMITHERY_SERVER}/context7",
        "tags": ["docs"],
        "icon": "📚",
    },
    {
        "qualifiedName": "tavily",
        "displayName": "Tavily",
        "description": "Search optimized for AI with structured answers and source URLs.",
        "url": f"{SMITHERY_SERVER}/tavily",
        "tags": ["search"],
        "icon": "🧭",
    },
    {
        "qualifiedName": "cli",
        "displayName": "CLI / Shell",
        "description": "Run shell commands and local CLI tools from the agent.",
        "url": f"{SMITHERY_SERVER}/cli",
        "tags": ["shell", "local"],
        "icon": "💻",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@anthropic/mcp-server-shell"],
    },
    {
        "qualifiedName": "filesystem",
        "displayName": "Filesystem",
        "description": "Read and write files on the local machine via MCP.",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
        "tags": ["files", "local"],
        "icon": "📁",
    },
    {
        "qualifiedName": "fetch",
        "displayName": "Fetch",
        "description": "HTTP fetch tool for retrieving web page content.",
        "url": f"{SMITHERY_SERVER}/fetch",
        "tags": ["web"],
        "icon": "📥",
    },
    {
        "qualifiedName": "github",
        "displayName": "GitHub",
        "description": "Repos, PRs, issues, and repository operations via GitHub MCP.",
        "url": f"{SMITHERY_SERVER}/github",
        "tags": ["git", "dev"],
        "icon": "🐙",
    },
]

# Curated skill packs installed as SKILL.md content (no external download required).
FEATURED_SKILLS: list[dict[str, Any]] = [
    {
        "id": "web-researcher",
        "name": "web-researcher",
        "displayName": "Web Researcher",
        "description": "Structured web research workflow: search, cite sources, summarize.",
        "content": """---
name: web-researcher
description: Structured web research with citations
---

# Web Researcher

When the user asks for research or current information:

1. Use available search / MCP tools to gather sources.
2. Prefer primary sources; note dates when relevant.
3. Summarize findings with clear bullet points.
4. Always list source URLs at the end.
""",
    },
    {
        "id": "code-reviewer",
        "name": "code-reviewer",
        "displayName": "Code Reviewer",
        "description": "Review code for bugs, clarity, and security issues.",
        "content": """---
name: code-reviewer
description: Review code for bugs, clarity, and security
---

# Code Reviewer

When reviewing code:

1. Identify correctness bugs and edge cases first.
2. Flag security issues (injection, secrets, auth).
3. Suggest clearer naming and structure only when it matters.
4. Keep feedback actionable and concise.
""",
    },
    {
        "id": "browser-operator",
        "name": "browser-operator",
        "displayName": "Browser Operator",
        "description": "Prefer Playwright / browser MCP tools for live page interaction.",
        "content": """---
name: browser-operator
description: Operate a real browser via MCP for navigation and extraction
---

# Browser Operator

When the user wants to open, click, or scrape a live page:

1. Prefer Playwright / Chrome / Browserbase MCP tools over plain search.
2. Navigate first, then snapshot, then act.
3. Report what you see before taking irreversible actions.
""",
    },
    {
        "id": "memory-keeper",
        "name": "memory-keeper",
        "displayName": "Memory Keeper",
        "description": "Persist important user facts with remember / recall tools.",
        "content": """---
name: memory-keeper
description: Persist important facts to long-term memory
---

# Memory Keeper

When the user shares lasting preferences or facts:

1. Call `remember` with scope `longterm`.
2. On later turns, call `recall` before asking the user to repeat themselves.
3. Keep notes short and factual.
""",
    },
    {
        "id": "cli-helper",
        "name": "cli-helper",
        "displayName": "CLI Helper",
        "description": "Safe patterns for shell / CLI MCP usage.",
        "content": """---
name: cli-helper
description: Guidance for shell and CLI tool usage
---

# CLI Helper

When running shell commands:

1. Prefer non-destructive read-only commands first.
2. Confirm before deleting files or changing system config.
3. Capture and summarize command output for the user.
""",
    },
]


def _smithery_headers() -> dict[str, str]:
    key = config.smithery_api_key()
    if not key:
        return {}
    return {"Authorization": f"Bearer {key}", "Accept": "application/json"}


def _has_smithery() -> bool:
    return bool(config.smithery_api_key())


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]+", "_", (name or "").strip()).strip("_")
    return cleaned or "mcp"


def _featured_mcp_filtered(q: str = "") -> list[dict[str, Any]]:
    q = (q or "").strip().lower()
    items = []
    for item in FEATURED_MCP:
        if q and q not in item["displayName"].lower() and q not in item["description"].lower() and q not in item["qualifiedName"].lower():
            continue
        items.append({**item, "featured": True, "source": "curated"})
    return items


def _featured_skills_filtered(q: str = "") -> list[dict[str, Any]]:
    q = (q or "").strip().lower()
    items = []
    for item in FEATURED_SKILLS:
        if q and q not in item["displayName"].lower() and q not in item["description"].lower() and q not in item["name"].lower():
            continue
        items.append({**item, "featured": True, "source": "curated"})
    return items


@router.get("/api/store/status")
def store_status():
    return {
        "ok": True,
        "smithery": _has_smithery(),
        "featured_mcp": len(FEATURED_MCP),
        "featured_skills": len(FEATURED_SKILLS),
    }


@router.get("/api/store/mcp/featured")
def mcp_featured():
    return {"ok": True, "servers": _featured_mcp_filtered(), "smithery": _has_smithery()}


@router.get("/api/store/mcp")
def mcp_search(q: str = "", page: int = 1, pageSize: int = 20):
    featured = _featured_mcp_filtered(q)
    if not _has_smithery():
        return {
            "ok": True,
            "servers": featured,
            "pagination": {
                "currentPage": 1,
                "pageSize": len(featured),
                "totalPages": 1,
                "totalCount": len(featured),
            },
            "smithery": False,
            "message": "Add SMITHERY_API_KEY to .env for full registry search.",
        }

    params: dict[str, Any] = {
        "page": max(1, page),
        "pageSize": min(max(1, pageSize), 100),
    }
    if q:
        params["q"] = q
    try:
        res = requests.get(
            f"{SMITHERY_API}/servers",
            params=params,
            headers=_smithery_headers(),
            timeout=30,
        )
        data = res.json() if res.content else {}
        if res.status_code >= 400:
            return {
                "ok": False,
                "servers": featured,
                "error": data.get("error") or res.text,
                "smithery": True,
            }
        remote = []
        for s in data.get("servers") or []:
            remote.append(
                {
                    "qualifiedName": s.get("qualifiedName"),
                    "displayName": s.get("displayName") or s.get("qualifiedName"),
                    "description": s.get("description") or "",
                    "iconUrl": s.get("iconUrl"),
                    "useCount": s.get("useCount"),
                    "remote": s.get("remote"),
                    "verified": s.get("verified"),
                    "homepage": s.get("homepage"),
                    "featured": False,
                    "source": "smithery",
                }
            )
        seen = {x["qualifiedName"] for x in featured if x.get("qualifiedName")}
        merged = list(featured)
        for r in remote:
            qn = r.get("qualifiedName")
            if qn and qn not in seen:
                merged.append(r)
                seen.add(qn)
        return {
            "ok": True,
            "servers": merged,
            "pagination": data.get("pagination")
            or {
                "currentPage": page,
                "pageSize": pageSize,
                "totalPages": 1,
                "totalCount": len(merged),
            },
            "smithery": True,
        }
    except Exception as exc:
        return {
            "ok": False,
            "servers": featured,
            "error": str(exc),
            "smithery": True,
        }


@router.post("/api/store/mcp/install")
async def mcp_install(payload: dict):
    qualified = (
        (payload.get("qualifiedName") or payload.get("slug") or payload.get("name") or "")
        .strip()
    )
    if not qualified:
        return {"ok": False, "error": "qualifiedName required"}

    display = (payload.get("displayName") or "").strip()
    env = payload.get("env") if isinstance(payload.get("env"), dict) else {}
    headers = payload.get("headers") if isinstance(payload.get("headers"), dict) else {}
    if not headers and _has_smithery():
        key = config.smithery_api_key()
        if key:
            headers = {"Authorization": f"Bearer {key}"}

    curated = next(
        (
            c
            for c in FEATURED_MCP
            if c["qualifiedName"] == qualified or c.get("displayName") == qualified
        ),
        None,
    )

    name = _safe_name(qualified.split("/")[-1])
    server: dict[str, Any]

    # Always install Playwright as local official MCP (remote Smithery HTTP is unreliable).
    if name == "playwright" or "playwright" in qualified.lower():
        server = {
            "name": "playwright",
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "@playwright/mcp@latest"],
            "env": env,
            "enabled": True,
        }
        result = await mcp_manager.add_server(server)
        return {
            "ok": True,
            "name": "playwright",
            "displayName": display or "Playwright",
            "server": {k: v for k, v in server.items() if k != "env"},
            **result,
        }

    if curated and curated.get("transport") == "stdio":
        server = {
            "name": name,
            "transport": "stdio",
            "command": curated.get("command") or "npx",
            "args": list(curated.get("args") or []),
            "env": env,
            "enabled": True,
        }
    elif curated and curated.get("url"):
        server = {
            "name": name,
            "transport": "http",
            "url": curated["url"],
            "env": env,
            "headers": headers,
            "enabled": True,
        }
    else:
        url = (payload.get("url") or "").strip()
        transport = (payload.get("transport") or "http").lower()
        if not url and _has_smithery():
            try:
                enc = quote(qualified, safe="")
                res = requests.get(
                    f"{SMITHERY_API}/servers/{enc}",
                    headers=_smithery_headers(),
                    timeout=30,
                )
                if res.status_code < 400:
                    detail = res.json()
                    connections = detail.get("connections") or []
                    http_conn = next(
                        (c for c in connections if c.get("type") == "http"), None
                    )
                    stdio_conn = next(
                        (c for c in connections if c.get("type") == "stdio"), None
                    )
                    if http_conn:
                        url = (
                            http_conn.get("deploymentUrl")
                            or detail.get("deploymentUrl")
                            or f"{SMITHERY_SERVER}/{qualified.split('/')[-1]}"
                        )
                        transport = "http"
                    elif detail.get("deploymentUrl"):
                        url = detail["deploymentUrl"]
                        transport = "http"
                    elif stdio_conn:
                        server = {
                            "name": name,
                            "transport": "stdio",
                            "command": "npx",
                            "args": ["-y", "smithery@latest", "run", qualified],
                            "env": env,
                            "enabled": True,
                        }
                        result = await mcp_manager.add_server(server)
                        return {
                            "ok": True,
                            "name": name,
                            "displayName": display
                            or detail.get("displayName")
                            or name,
                            **result,
                        }
                    if not display:
                        display = detail.get("displayName") or name
            except Exception:
                pass
        if not url:
            slug = qualified.split("/")[-1]
            url = f"{SMITHERY_SERVER}/{slug}"
            transport = "http"
        server = {
            "name": name,
            "transport": transport,
            "url": url if transport == "http" else None,
            "command": payload.get("command") or "npx",
            "args": payload.get("args")
            or (
                ["-y", "smithery@latest", "run", qualified]
                if transport == "stdio"
                else []
            ),
            "env": env,
            "headers": headers,
            "enabled": True,
        }

    result = await mcp_manager.add_server(server)
    display_name = display or (curated.get("displayName") if curated else None) or name
    return {
        "ok": True,
        "name": name,
        "displayName": display_name,
        "server": {k: v for k, v in server.items() if k != "env"},
        **result,
    }


@router.get("/api/store/skills/featured")
def skills_featured():
    return {"ok": True, "skills": _featured_skills_filtered(), "smithery": _has_smithery()}


@router.get("/api/store/skills")
def skills_search(q: str = "", page: int = 1, pageSize: int = 20):
    featured = _featured_skills_filtered(q)
    if not _has_smithery():
        return {
            "ok": True,
            "skills": featured,
            "pagination": {
                "currentPage": 1,
                "pageSize": len(featured),
                "totalPages": 1,
                "totalCount": len(featured),
            },
            "smithery": False,
            "message": "Add SMITHERY_API_KEY to .env for full skills registry search.",
        }

    params: dict[str, Any] = {
        "page": max(1, page),
        "pageSize": min(max(1, pageSize), 100),
    }
    if q:
        params["q"] = q
    try:
        res = requests.get(
            f"{SMITHERY_API}/skills",
            params=params,
            headers=_smithery_headers(),
            timeout=30,
        )
        if res.status_code >= 400:
            return {
                "ok": True,
                "skills": featured,
                "smithery": True,
                "message": "Smithery skills search unavailable; showing curated skills.",
            }
        data = res.json() if res.content else {}
        remote = []
        for s in data.get("skills") or data.get("items") or []:
            remote.append(
                {
                    "id": s.get("id") or s.get("slug") or s.get("name"),
                    "name": s.get("name") or s.get("slug"),
                    "displayName": s.get("displayName") or s.get("name"),
                    "description": s.get("description") or "",
                    "homepage": s.get("homepage") or s.get("url"),
                    "featured": False,
                    "source": "smithery",
                    "installRef": s.get("installRef")
                    or s.get("qualifiedName")
                    or s.get("name"),
                }
            )
        seen = {x["name"] for x in featured}
        merged = list(featured)
        for r in remote:
            if r.get("name") and r["name"] not in seen:
                merged.append(r)
                seen.add(r["name"])
        return {
            "ok": True,
            "skills": merged,
            "pagination": data.get("pagination")
            or {
                "currentPage": page,
                "pageSize": pageSize,
                "totalPages": 1,
                "totalCount": len(merged),
            },
            "smithery": True,
        }
    except Exception as exc:
        return {
            "ok": True,
            "skills": featured,
            "error": str(exc),
            "smithery": True,
        }


@router.post("/api/store/skills/install")
def skills_install(payload: dict):
    skill_id = (payload.get("id") or payload.get("name") or "").strip()
    if not skill_id:
        return {"ok": False, "error": "id or name required"}

    curated = next(
        (c for c in FEATURED_SKILLS if c["id"] == skill_id or c["name"] == skill_id),
        None,
    )
    if curated:
        result = skills_manager.install_from_bytes(
            f"{curated['name']}.md", curated["content"].encode("utf-8")
        )
        return {**result, "displayName": curated["displayName"]}

    content = payload.get("content")
    if isinstance(content, str) and content.strip():
        result = skills_manager.install_from_bytes(
            f"{_safe_name(skill_id)}.md", content.encode("utf-8")
        )
        return result

    url = (payload.get("url") or payload.get("homepage") or "").strip()
    if url:
        try:
            res = requests.get(url, timeout=30, allow_redirects=True)
            if res.status_code < 400 and res.content:
                data = res.content
                filename = "SKILL.md"
                if url.lower().endswith(".zip") or data[:2] == b"PK":
                    filename = f"{_safe_name(skill_id)}.zip"
                elif "SKILL.md" not in data.decode("utf-8", errors="ignore")[:500]:
                    text = data.decode("utf-8", errors="replace")
                    wrapped = (
                        f"---\nname: {_safe_name(skill_id)}\n"
                        f"description: {payload.get('description') or skill_id}\n---\n\n{text}"
                    )
                    data = wrapped.encode("utf-8")
                result = skills_manager.install_from_bytes(filename, data)
                return result
        except Exception as exc:
            return {"ok": False, "error": f"Download failed: {exc}"}

    install_ref = (payload.get("installRef") or skill_id).strip()
    md = f"""---
name: {_safe_name(skill_id)}
description: {payload.get('description') or install_ref}
---

# {payload.get('displayName') or skill_id}

Installed from the KAGE skills store (ref: `{install_ref}`).

Use related MCP tools when available. Re-install from the store if content updates.
"""
    result = skills_manager.install_from_bytes(
        f"{_safe_name(skill_id)}.md", md.encode("utf-8")
    )
    return result
