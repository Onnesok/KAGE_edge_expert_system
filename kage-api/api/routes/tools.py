"""Unified tool catalog + direct execution."""

from __future__ import annotations

from fastapi import APIRouter

from core.tools.base import ToolContext
from core.tools.registry import registry

router = APIRouter()


@router.get("/api/tools")
@router.get("/tools")
def list_tools():
    return registry.catalog()


@router.post("/api/tools/run")
async def run_tool(payload: dict):
    tool = (payload.get("tool") or "").strip()
    if not tool:
        return {"ok": False, "error": "No tool name provided"}
    params = payload.get("params") or {}
    result = await registry.execute(tool, params, ToolContext(session_id="rest"))
    return {
        "ok": result.ok,
        "result": result.content,
        "error": None if result.ok else result.content,
        "attachments": result.attachments,
    }
