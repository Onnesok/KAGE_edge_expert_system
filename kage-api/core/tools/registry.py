"""The unified tool registry.

Merges three sources into one catalog the agent loop can call:
  1. built-in adapters (core/tools/builtin)
  2. installed Skills (core/skills)
  3. connected MCP servers (core/mcp)

Tool names are unique; MCP tools are namespaced `mcp__<server>__<tool>` and
skill tools `skill__<skill>__<tool>` to avoid collisions.
"""

from __future__ import annotations

import asyncio
import inspect
import threading
from typing import Any, Optional

from core import config
from core.runtime import CancelToken, run_blocking
from core.schemas import ToolResult, ToolSpec
from core.tools.base import ToolContext


class ToolRegistry:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._builtin: dict[str, ToolSpec] = {}
        self._skills: dict[str, ToolSpec] = {}
        self._mcp: dict[str, ToolSpec] = {}

    # ------------------------------------------------------------------ #
    # Registration
    # ------------------------------------------------------------------ #
    def register_builtin(self, spec: ToolSpec) -> None:
        with self._lock:
            self._builtin[spec.name] = spec

    def set_skill_tools(self, specs: list[ToolSpec]) -> None:
        with self._lock:
            self._skills = {s.name: s for s in specs}

    def set_mcp_tools(self, specs: list[ToolSpec]) -> None:
        with self._lock:
            self._mcp = {s.name: s for s in specs}

    # ------------------------------------------------------------------ #
    # Lookup
    # ------------------------------------------------------------------ #
    def get(self, name: str) -> Optional[ToolSpec]:
        with self._lock:
            return self._mcp.get(name) or self._skills.get(name) or self._builtin.get(name)

    def all_specs(self) -> list[ToolSpec]:
        with self._lock:
            merged: dict[str, ToolSpec] = {}
            merged.update(self._builtin)
            merged.update(self._skills)
            merged.update(self._mcp)
            return list(merged.values())

    def specs_for_agent(self) -> list[ToolSpec]:
        """Tools exposed to the model (respects enabled-skills; hides legacy Flask browser when MCP browser is live)."""
        enabled = config.load().get("skills", {}).get("enabled")
        specs = self.all_specs()
        has_mcp_browser = any(
            s.name.startswith("mcp__") and s.name.endswith("__browser_navigate")
            for s in specs
        )
        # Legacy Flask wrappers confuse the model into asking for :5000.
        _LEGACY_FLASK = {
            "playwright_navigate",
            "playwright_snapshot",
            "playwright_click",
            "playwright_type",
            "playwright_press_key",
            "playwright_screenshot",
            "playwright_close",
        }
        out = []
        for s in specs:
            if s.source == "skill":
                skill_name = s.name.split("__")[1] if "__" in s.name else s.name
                if enabled is not None and skill_name not in set(enabled):
                    continue
            if has_mcp_browser and s.name in _LEGACY_FLASK:
                continue
            if has_mcp_browser and s.name == "browser_search":
                # Prefer raw MCP browser tools; keep browser_search only as optional helper
                # but rewrite is already MCP-first — still expose it as a convenience.
                pass
            out.append(s)
        return out

    # ------------------------------------------------------------------ #
    # Catalog (kage-web shape)
    # ------------------------------------------------------------------ #
    def catalog(self) -> dict[str, Any]:
        specs = self.all_specs()
        tools = [s.to_catalog_entry() for s in specs]
        categories: dict[str, list[dict]] = {}
        for entry in tools:
            categories.setdefault(entry["category"], []).append(entry)

        by_source: dict[str, list[dict]] = {"builtin": [], "mcp": [], "skill": [], "other": []}
        for entry in tools:
            src = str(entry.get("source") or "other")
            if src not in by_source:
                src = "other"
            by_source[src].append(entry)

        # Essentials + memory + a few high-value MCP entry points.
        featured_ids = [
            "web_search",
            "take_and_analyze_photo",
            "get_sensors",
            "remember",
            "recall",
            "browser_search",
            "start_anomaly_detection",
            "stop_anomaly_detection",
        ]
        featured_set = set(featured_ids)
        for t in tools:
            tid = str(t.get("id") or "")
            if tid.endswith("__browser_navigate") or tid.endswith("__browser_snapshot"):
                featured_set.add(tid)
            if t.get("source") == "skill":
                featured_set.add(tid)
        featured = [t for t in tools if t["id"] in featured_set]
        # Stable order: builtins first, then mcp, then skills.
        order = {tid: i for i, tid in enumerate(featured_ids)}
        featured.sort(
            key=lambda t: (
                0 if t.get("source") == "builtin" else 1 if t.get("source") == "mcp" else 2,
                order.get(t["id"], 99),
                t.get("label") or "",
            )
        )

        return {
            "tools": tools,
            "categories": categories,
            "by_source": by_source,
            "featured_tools": featured,
            "count": len(tools),
            "counts": {
                "total": len(tools),
                "builtin": len(by_source["builtin"]),
                "mcp": len(by_source["mcp"]),
                "skill": len(by_source["skill"]),
            },
        }

    # ------------------------------------------------------------------ #
    # Execution
    # ------------------------------------------------------------------ #
    async def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        ctx: Optional[ToolContext] = None,
        *,
        call_id: str = "",
        timeout: Optional[float] = None,
    ) -> ToolResult:
        spec = self.get(name)
        if spec is None:
            return ToolResult(call_id=call_id, name=name, content=f"Unknown tool: {name}", ok=False)
        if spec.handler is None:
            return ToolResult(call_id=call_id, name=name, content=f"Tool '{name}' has no handler", ok=False)

        ctx = ctx or ToolContext()
        timeout = timeout if timeout is not None else config.agent().get("tool_timeout", 60)

        try:
            if inspect.iscoroutinefunction(spec.handler):
                coro = spec.handler(arguments, ctx)
                result = await asyncio.wait_for(coro, timeout=timeout)
            else:
                # Run blocking handler on the pool with a timeout.
                result = await asyncio.wait_for(
                    run_blocking(spec.handler, arguments, ctx), timeout=timeout
                )
        except asyncio.TimeoutError:
            return ToolResult(
                call_id=call_id, name=name, content=f"Tool '{name}' timed out", ok=False, aborted=True
            )
        except asyncio.CancelledError:
            return ToolResult(
                call_id=call_id, name=name, content=f"Tool '{name}' aborted", ok=False, aborted=True
            )
        except Exception as exc:
            return ToolResult(call_id=call_id, name=name, content=f"Tool error: {exc}", ok=False)

        attachments: list[dict] = []
        if isinstance(result, dict):
            attachments = result.get("attachments", []) or []
            content = result.get("content") or result.get("result") or str(result)
        else:
            content = str(result)

        # Auto-extract file attachments referenced in text output.
        if not attachments:
            try:
                from core.services.files import extract_attachments

                attachments = extract_attachments(content)
            except Exception:
                attachments = []

        return ToolResult(
            call_id=call_id, name=name, content=content, ok=True, attachments=attachments
        )


# Singleton
registry = ToolRegistry()
