"""LLM provider protocol.

Every provider exposes a *blocking* generator `stream(...)` that yields
`LLMEvent`s. Blocking is intentional — the agent loop consumes it via
`core.runtime.stream_blocking`, which runs it on a worker thread and applies
backpressure + cancellation. This keeps each provider implementation simple
(plain synchronous SDK calls) while remaining fully async at the edges.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any, Iterator, Optional

from core.runtime import CancelToken
from core.schemas import LLMEvent, Message, ToolSpec


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def available(self) -> bool:
        """Whether this provider is configured and usable."""

    @abstractmethod
    def list_models(self) -> list[str]:
        """Return known/available model ids (best-effort)."""

    def supports_tools(self, model: str) -> bool:
        """Whether `model` can use native function-calling. Cloud providers do."""
        return True

    @abstractmethod
    def stream(
        self,
        messages: list[Message],
        *,
        model: str,
        tools: Optional[list[ToolSpec]] = None,
        temperature: float = 0.7,
        cancel: Optional[CancelToken] = None,
    ) -> Iterator[LLMEvent]:
        """Yield LLMEvents (text deltas, tool_calls, done, error)."""

    # ------------------------------------------------------------------ #
    # Convenience: collect a full response (used by the thin router).
    # ------------------------------------------------------------------ #
    def complete(
        self,
        messages: list[Message],
        *,
        model: str,
        temperature: float = 0.2,
        cancel: Optional[CancelToken] = None,
    ) -> str:
        parts: list[str] = []
        for ev in self.stream(
            messages, model=model, tools=None, temperature=temperature, cancel=cancel
        ):
            if ev.type == "text":
                parts.append(ev.text)
            elif ev.type == "error":
                raise RuntimeError(ev.error)
        return "".join(parts)


# --------------------------------------------------------------------------- #
# Shared message conversions
# --------------------------------------------------------------------------- #
def to_openai_messages(messages: list[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "assistant" and m.tool_calls:
            out.append(
                {
                    "role": "assistant",
                    "content": m.content or None,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": json.dumps(tc.arguments or {}),
                            },
                        }
                        for tc in m.tool_calls
                    ],
                }
            )
        elif m.role == "tool":
            out.append(
                {
                    "role": "tool",
                    "tool_call_id": m.tool_call_id or "",
                    "content": m.content or "",
                }
            )
        else:
            entry: dict[str, Any] = {"role": m.role, "content": m.content or ""}
            out.append(entry)
    return out


def to_ollama_messages(messages: list[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "assistant" and m.tool_calls:
            out.append(
                {
                    "role": "assistant",
                    "content": m.content or "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": tc.name,
                                "arguments": tc.arguments or {},
                            }
                        }
                        for tc in m.tool_calls
                    ],
                }
            )
        elif m.role == "tool":
            out.append(
                {
                    "role": "tool",
                    "content": m.content or "",
                    "name": m.name or "",
                }
            )
        else:
            entry: dict[str, Any] = {"role": m.role, "content": m.content or ""}
            if m.images:
                entry["images"] = m.images
            out.append(entry)
    return out
