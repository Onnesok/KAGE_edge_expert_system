"""Tool permission policy (agent-proposes / host-decides)."""

from __future__ import annotations

from fastapi import APIRouter

from core import config, permissions

router = APIRouter()


@router.get("/api/permissions")
def get_permissions():
    from core.tools.registry import registry

    policy = config.permissions()
    tools = []
    for spec in registry.all_specs():
        tools.append(
            {
                "tool": spec.name,
                "label": spec.label or spec.name,
                "policy": permissions.policy_for(spec.name, spec),
                "dangerous": spec.dangerous,
            }
        )
    return {"default": policy.get("default", "auto"), "tools": tools}


@router.post("/api/permissions")
def set_permission(payload: dict):
    if "default" in payload and payload["default"]:
        permissions.set_default(payload["default"])
    tool = payload.get("tool")
    policy = payload.get("policy")
    if tool and policy:
        permissions.set_policy(tool, policy)
    return {"ok": True, "permissions": config.permissions()}
