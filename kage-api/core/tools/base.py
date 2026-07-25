"""Tool execution context + small helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from core.runtime import CancelToken


@dataclass
class ToolContext:
    """Runtime context passed to every tool handler."""

    session_id: str = ""
    route: str = ""
    cancel: Optional[CancelToken] = None
    emit: Optional[Callable[[str, dict], Any]] = None  # emit(event_name, payload)
    extra: dict[str, Any] = field(default_factory=dict)

    def cancelled(self) -> bool:
        return bool(self.cancel and self.cancel.is_set())


def obj_schema(**props: dict[str, Any]) -> dict[str, Any]:
    """Build a JSON-schema object from {name: {schema...}} with `required`."""
    required = [name for name, s in props.items() if s.pop("_required", False)]
    return {
        "type": "object",
        "properties": props,
        "required": required,
    }
