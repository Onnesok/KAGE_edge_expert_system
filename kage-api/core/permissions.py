"""Permission policy — "agent proposes, host decides".

Pure policy resolution. The actual ask/approve round-trip (emit event, await the
user's response) is coordinated by the session, which owns the WebSocket
subscribers and pending-permission futures.
"""

from __future__ import annotations

from typing import Literal, Optional

from core import config
from core.schemas import ToolSpec

Policy = Literal["auto", "ask", "deny"]

# Built-in tools considered sensitive by default even without explicit config.
_DANGEROUS_HINTS = (
    "write_file",
    "delete",
    "shell",
    "exec",
    "dashboard",
    "control",
)


def policy_for(tool_name: str, spec: Optional[ToolSpec] = None) -> Policy:
    perms = config.permissions()
    overrides = perms.get("tools", {}) or {}
    if tool_name in overrides:
        return overrides[tool_name]  # type: ignore[return-value]

    # Protocol MCP tools: follow default unless marked dangerous or clearly destructive.
    if tool_name.startswith("mcp__"):
        if spec is not None and spec.dangerous:
            return "ask"
        short = tool_name.split("__")[-1].lower()
        if any(k in short for k in ("delete", "remove", "destroy", "send_email", "send_message")):
            return "ask"
        return perms.get("default", "auto")  # type: ignore[return-value]

    # Skill / MCP tools may declare themselves dangerous.
    if spec is not None and spec.dangerous:
        return "ask"

    lowered = tool_name.lower()
    if any(hint in lowered for hint in _DANGEROUS_HINTS):
        # Only escalate for obviously mutating verbs, not read-only lookups.
        if any(k in lowered for k in ("write", "delete", "shell", "exec", "navigate", "control")):
            return "ask"

    return perms.get("default", "auto")  # type: ignore[return-value]


def set_policy(tool_name: str, policy: Policy) -> dict:
    return config.update({"permissions": {"tools": {tool_name: policy}}})


def set_default(policy: Policy) -> dict:
    return config.update({"permissions": {"default": policy}})
