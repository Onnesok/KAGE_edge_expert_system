"""Startup / shutdown wiring for the agentic core."""

from __future__ import annotations


def init_sync() -> None:
    """Synchronous init: register built-in tools + load installed skills."""
    from core.tools.builtin import register_all

    register_all()

    try:
        from core.skills import manager as skills_manager

        skills_manager.refresh()
    except Exception:
        pass


async def init_async() -> dict:
    """Async init: connect MCP servers (best-effort)."""
    try:
        from core.mcp import manager as mcp_manager

        return await mcp_manager.start_all()
    except Exception as exc:
        return {"servers": [], "tool_count": 0, "error": str(exc)}


async def shutdown() -> None:
    from core.runtime import shutdown as pool_shutdown
    from core.services.camera import camera
    from core.session import manager as session_manager

    try:
        await session_manager.shutdown()
    except Exception:
        pass
    try:
        camera.stop()
    except Exception:
        pass
    try:
        from core.mcp import manager as mcp_manager

        await mcp_manager.stop_all()
    except Exception:
        pass
    pool_shutdown()
