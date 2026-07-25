"""MCP servers — list / add / remove."""

from __future__ import annotations

from fastapi import APIRouter

from core.mcp import manager as mcp_manager

router = APIRouter()


@router.get("/api/mcp/servers")
def list_servers():
    return {"servers": mcp_manager.status()}


@router.post("/api/mcp/servers")
async def add_server(payload: dict):
    name = (payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Server name required"}
    server = {
        "name": name,
        "transport": (payload.get("transport") or "stdio").lower(),
        "command": payload.get("command"),
        "args": payload.get("args") or [],
        "url": payload.get("url"),
        "env": payload.get("env") or {},
        "enabled": payload.get("enabled", True),
    }
    result = await mcp_manager.add_server(server)
    return {"ok": True, **result}


@router.delete("/api/mcp/servers/{name}")
async def remove_server(name: str):
    result = await mcp_manager.remove_server(name)
    return {"ok": True, **result}


@router.post("/api/mcp/restart")
async def restart():
    result = await mcp_manager.start_all()
    return {"ok": True, **result}
