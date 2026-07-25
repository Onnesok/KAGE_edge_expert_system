"""General settings + ELSA hardware IP."""

from __future__ import annotations

from fastapi import APIRouter

from core import config

router = APIRouter()


@router.get("/api/settings")
def get_settings():
    return config.public_settings()


@router.post("/api/settings")
def update_settings(payload: dict):
    """Update agent config (max_steps, step_timeout, on_busy, persona, skills)."""
    patch: dict = {}
    agent_patch = {}
    for key in ("max_steps", "step_timeout", "tool_timeout", "on_busy", "ws_disconnect", "persona"):
        if key in payload and payload[key] is not None:
            agent_patch[key] = payload[key]
    if agent_patch:
        patch["agent"] = agent_patch
    if "skills_enabled" in payload:
        patch["skills"] = {"enabled": payload["skills_enabled"]}
    if not patch:
        return {"ok": False, "error": "Nothing to update"}
    config.update(patch)
    return {"ok": True, "settings": config.public_settings()}


@router.post("/api/settings/elsa")
def set_elsa(payload: dict):
    from core.services.elsa import set_elsa_ip
    from core.services.sensors import get_elsa_status

    ip = (payload.get("ip") or payload.get("elsa_ip") or "").strip()
    try:
        elsa_ip = set_elsa_ip(ip)
        get_elsa_status(force_refresh=True)
        return {"ok": True, "elsa_ip": elsa_ip}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
