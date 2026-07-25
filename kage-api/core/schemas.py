"""Shared data structures for the agentic core.

Kept dependency-light: dataclasses for hot-path internal objects (messages,
events, tool calls) and plain dicts for the WS/REST wire format.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional

RouteId = Literal[
    "environmental",
    "guarded_health",
    "visual_vlm",
    "web_grounded",
    "dashboard_control",
    "local_general",
]

VALID_ROUTES: tuple[str, ...] = (
    "environmental",
    "guarded_health",
    "visual_vlm",
    "web_grounded",
    "dashboard_control",
    "local_general",
)


def new_id(prefix: str = "id") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


# --------------------------------------------------------------------------- #
# Chat messages
# --------------------------------------------------------------------------- #
@dataclass
class ToolCall:
    """A tool invocation requested by the model."""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "arguments": self.arguments}


@dataclass
class Message:
    """A single conversation message (OpenAI-ish shape, provider-agnostic)."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: Optional[str] = None
    name: Optional[str] = None  # tool name for role=="tool"
    images: list[str] = field(default_factory=list)  # base64 for vision

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.tool_calls:
            d["tool_calls"] = [tc.to_dict() for tc in self.tool_calls]
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        if self.name:
            d["name"] = self.name
        if self.images:
            d["images"] = self.images
        return d


@dataclass
class ToolResult:
    call_id: str
    name: str
    content: str
    ok: bool = True
    aborted: bool = False
    attachments: list[dict[str, Any]] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Provider streaming events
# --------------------------------------------------------------------------- #
@dataclass
class LLMEvent:
    """Emitted by provider `.stream()`.

    type:
      - "text": incremental text delta in `.text`
      - "tool_calls": complete tool calls in `.tool_calls`
      - "done": stream finished (`.finish_reason`)
      - "error": provider error in `.error`
    """

    type: Literal["text", "tool_calls", "done", "error"]
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = ""
    error: str = ""


# --------------------------------------------------------------------------- #
# Tool specification (unified across builtin / skill / mcp)
# --------------------------------------------------------------------------- #
@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema object
    source: Literal["builtin", "skill", "mcp"] = "builtin"
    category: str = "general"
    label: str = ""
    dangerous: bool = False
    # handler(args: dict, ctx) -> str | dict ; may be sync or async
    handler: Optional[Callable[..., Any]] = None

    def to_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters
                or {"type": "object", "properties": {}},
            },
        }

    def to_catalog_entry(self) -> dict[str, Any]:
        """Shape consumed by kage-web's tool catalog."""
        props = (self.parameters or {}).get("properties", {}) or {}
        required = set((self.parameters or {}).get("required", []) or [])
        params = []
        for pname, pschema in props.items():
            params.append(
                {
                    "name": pname,
                    "label": pschema.get("title") or pname.replace("_", " ").title(),
                    "type": pschema.get("type", "string"),
                    "default": pschema.get("default", ""),
                    "required": pname in required,
                    "description": pschema.get("description", ""),
                }
            )
        return {
            "id": self.name,
            "label": self.label or self.name.replace("_", " ").title(),
            "category": self.category,
            "description": self.description,
            "source": self.source,
            "dangerous": self.dangerous,
            "params": params,
        }


# --------------------------------------------------------------------------- #
# Router decision
# --------------------------------------------------------------------------- #
@dataclass
class RouteDecision:
    route: str = "local_general"
    model_hint: str = ""
    reasoning: str = ""

    def normalized(self) -> "RouteDecision":
        if self.route not in VALID_ROUTES:
            self.route = "local_general"
        return self


# --------------------------------------------------------------------------- #
# Stream events -> WS / SSE
# --------------------------------------------------------------------------- #
def event(kind: str, **payload: Any) -> dict[str, Any]:
    """Build a server-push event frame."""
    return {"type": "event", "event": kind, "payload": payload, "ts": time.time()}
