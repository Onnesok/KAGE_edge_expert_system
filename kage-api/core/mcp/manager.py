"""Manage N MCP servers and expose their tools in the unified registry."""

from __future__ import annotations

from typing import Any

from core import config
from core.mcp.client import MCPConnection
from core.schemas import ToolSpec
from core.tools.base import ToolContext
from core.tools.registry import registry

_connections: dict[str, MCPConnection] = {}

# Official local Playwright MCP — reliable; Smithery remote HTTP often fails.
_PLAYWRIGHT_STDIO = {
    "name": "playwright",
    "transport": "stdio",
    "command": "npx",
    "args": ["-y", "@playwright/mcp@latest"],
    "env": {},
    "enabled": True,
}


def _make_handler(conn: MCPConnection, tool_name: str):
    async def handler(args: dict[str, Any], ctx: ToolContext) -> str:
        try:
            return await conn.call(tool_name, args)
        except Exception as exc:
            from core.mcp.hints import format_tool_failure

            # Raise so registry marks ok=False and the model sees a real failure.
            raise RuntimeError(
                format_tool_failure(conn.name, tool_name, exc, conn.spec)
            ) from exc

    return handler


def _normalize_server(srv: dict[str, Any]) -> dict[str, Any]:
    """Rewrite known-broken remote Playwright installs to local stdio."""
    out = dict(srv)
    name = (out.get("name") or "").lower()
    url = (out.get("url") or "").lower()
    transport = (out.get("transport") or "stdio").lower()
    if name == "playwright" or "playwright" in url:
        if transport in ("http", "streamable-http", "streamable_http") or (
            "smithery.ai" in url and "playwright" in url
        ):
            fixed = dict(_PLAYWRIGHT_STDIO)
            fixed["enabled"] = out.get("enabled", True)
            return fixed
        if transport == "stdio" and not out.get("command"):
            fixed = dict(_PLAYWRIGHT_STDIO)
            fixed["enabled"] = out.get("enabled", True)
            return fixed
    return out


def _persist_normalized(servers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = [_normalize_server(s) for s in servers]
    if normalized != servers:
        try:
            config.set_mcp_servers(normalized)
        except Exception:
            pass
    return normalized


async def start_all() -> dict[str, Any]:
    """(Re)connect all enabled MCP servers and refresh the registry tools."""
    await stop_all()
    specs: list[ToolSpec] = []
    results: list[dict[str, Any]] = []

    servers = _persist_normalized(config.mcp_servers())
    for srv in servers:
        if not srv.get("enabled", True):
            continue
        name = srv.get("name", "mcp")
        conn = MCPConnection(srv)
        try:
            await conn.start()
        except Exception as exc:
            conn.error = str(exc)
            conn.healthy = False
            _connections[name] = conn
            results.append({"name": name, "ok": False, "error": str(exc)})
            continue
        _connections[name] = conn
        if not conn.healthy:
            results.append({"name": name, "ok": False, "error": conn.error})
            continue
        for tool in conn.tools:
            full = f"mcp__{name}__{tool['name']}"
            specs.append(
                ToolSpec(
                    name=full,
                    label=tool["name"].replace("_", " ").title(),
                    description=tool.get("description") or tool["name"],
                    category=f"mcp:{name}",
                    parameters=tool.get("input_schema")
                    or {"type": "object", "properties": {}},
                    source="mcp",
                    handler=_make_handler(conn, tool["name"]),
                )
            )
        results.append({"name": name, "ok": True, "tools": len(conn.tools)})

    registry.set_mcp_tools(specs)
    return {"servers": results, "tool_count": len(specs)}


async def stop_all() -> None:
    for conn in list(_connections.values()):
        try:
            await conn.stop()
        except Exception:
            pass
    _connections.clear()
    registry.set_mcp_tools([])


def status() -> list[dict[str, Any]]:
    from core.mcp.hints import hint_for_error

    out = []
    for srv in config.mcp_servers():
        srv = _normalize_server(srv)
        name = srv.get("name", "mcp")
        conn = _connections.get(name)
        error = (conn.error if conn else "") or ""
        connected = bool(conn and conn.healthy)
        hint = ""
        if not connected and (error or srv.get("enabled", True)):
            hint = hint_for_error(
                error or "not connected",
                name=name,
                transport=str(srv.get("transport") or ""),
                url=str(srv.get("url") or ""),
            )
        out.append(
            {
                "name": name,
                "transport": srv.get("transport", "stdio"),
                "enabled": srv.get("enabled", True),
                "connected": connected,
                "error": error or ("not connected" if srv.get("enabled", True) and not connected else ""),
                "hint": hint,
                "url": srv.get("url") or "",
                "command": srv.get("command") or "",
                "tools": len(conn.tools) if conn else 0,
            }
        )
    return out


async def add_server(server: dict[str, Any]) -> dict[str, Any]:
    server = _normalize_server(server)
    servers = config.mcp_servers()
    servers = [s for s in servers if s.get("name") != server.get("name")]
    servers.append(server)
    config.set_mcp_servers(servers)
    return await start_all()


async def remove_server(name: str) -> dict[str, Any]:
    servers = [s for s in config.mcp_servers() if s.get("name") != name]
    config.set_mcp_servers(servers)
    return await start_all()
