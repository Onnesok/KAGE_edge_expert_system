"""REST routers for the KAGE gateway."""

from fastapi import APIRouter

from api.routes import (
    chat,
    files,
    mcp,
    memory,
    permissions,
    providers,
    sensors,
    settings,
    skills,
    status,
    store,
    tools,
)


def all_routers() -> list[APIRouter]:
    return [
        status.router,
        chat.router,
        tools.router,
        skills.router,
        mcp.router,
        memory.router,
        store.router,
        providers.router,
        permissions.router,
        sensors.router,
        settings.router,
        files.router,
    ]
