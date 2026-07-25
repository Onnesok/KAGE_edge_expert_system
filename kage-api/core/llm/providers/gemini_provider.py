"""Gemini provider — Google models with function calling + streaming."""

from __future__ import annotations

from typing import Any, Iterator, Optional

from core import config
from core.llm.base import LLMProvider
from core.runtime import CancelToken
from core.schemas import LLMEvent, Message, ToolCall, ToolSpec, new_id

try:
    import google.generativeai as genai

    _GENAI_IMPORT = True
except Exception:  # pragma: no cover
    _GENAI_IMPORT = False


def _coerce(value: Any) -> Any:
    """Convert protobuf composite values into plain Python."""
    try:
        from google.protobuf.struct_pb2 import Struct, ListValue  # noqa: F401
    except Exception:
        pass
    if hasattr(value, "items"):
        return {k: _coerce(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_coerce(v) for v in value]
    return value


def _clean_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Strip JSON-schema keys Gemini rejects."""
    if not isinstance(schema, dict):
        return {"type": "object"}
    allowed = {"type", "description", "properties", "required", "items", "enum"}
    out: dict[str, Any] = {}
    for k, v in schema.items():
        if k not in allowed:
            continue
        if k == "properties" and isinstance(v, dict):
            out[k] = {pk: _clean_schema(pv) for pk, pv in v.items()}
        elif k == "items" and isinstance(v, dict):
            out[k] = _clean_schema(v)
        else:
            out[k] = v
    out.setdefault("type", "object")
    return out


class GeminiProvider(LLMProvider):
    name = "gemini"

    def available(self) -> bool:
        return _GENAI_IMPORT and bool(config.api_key("gemini"))

    def list_models(self) -> list[str]:
        configured = config.provider_config("gemini").get("models") or []
        if not self.available():
            return configured
        try:
            genai.configure(api_key=config.api_key("gemini"))
            names = [
                m.name.replace("models/", "")
                for m in genai.list_models()
                if "generateContent" in getattr(m, "supported_generation_methods", [])
            ]
            return names or configured
        except Exception:
            return configured

    def _build_contents(self, messages: list[Message]) -> tuple[str, list[dict]]:
        system_parts: list[str] = []
        contents: list[dict] = []
        for m in messages:
            if m.role == "system":
                if m.content:
                    system_parts.append(m.content)
            elif m.role == "user":
                parts: list[Any] = []
                if m.content:
                    parts.append({"text": m.content})
                for img in m.images:
                    parts.append({"inline_data": {"mime_type": "image/jpeg", "data": img}})
                contents.append({"role": "user", "parts": parts or [{"text": ""}]})
            elif m.role == "assistant":
                parts = []
                if m.content:
                    parts.append({"text": m.content})
                for tc in m.tool_calls:
                    parts.append({"function_call": {"name": tc.name, "args": tc.arguments}})
                contents.append({"role": "model", "parts": parts or [{"text": ""}]})
            elif m.role == "tool":
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "function_response": {
                                    "name": m.name or "tool",
                                    "response": {"result": m.content},
                                }
                            }
                        ],
                    }
                )
        return "\n\n".join(system_parts).strip(), contents

    def stream(
        self,
        messages: list[Message],
        *,
        model: str,
        tools: Optional[list[ToolSpec]] = None,
        temperature: float = 0.7,
        cancel: Optional[CancelToken] = None,
    ) -> Iterator[LLMEvent]:
        if not _GENAI_IMPORT:
            yield LLMEvent(type="error", error="google-generativeai not installed")
            return
        if not config.api_key("gemini"):
            yield LLMEvent(type="error", error="Gemini API key not configured")
            return

        try:
            genai.configure(api_key=config.api_key("gemini"))
            system_instruction, contents = self._build_contents(messages)

            tool_config = None
            if tools:
                tool_config = [
                    {
                        "function_declarations": [
                            {
                                "name": t.name,
                                "description": t.description,
                                "parameters": _clean_schema(t.parameters),
                            }
                            for t in tools
                        ]
                    }
                ]

            gm = genai.GenerativeModel(
                model_name=model,
                system_instruction=system_instruction or None,
                tools=tool_config,
            )
            resp = gm.generate_content(
                contents,
                stream=True,
                generation_config={"temperature": temperature},
            )

            calls: list[ToolCall] = []
            for chunk in resp:
                if cancel and cancel.is_set():
                    break
                for cand in getattr(chunk, "candidates", None) or []:
                    content = getattr(cand, "content", None)
                    for part in getattr(content, "parts", None) or []:
                        text = getattr(part, "text", None)
                        if text:
                            yield LLMEvent(type="text", text=text)
                        fc = getattr(part, "function_call", None)
                        if fc and getattr(fc, "name", None):
                            calls.append(
                                ToolCall(
                                    id=new_id("call"),
                                    name=fc.name,
                                    arguments=_coerce(getattr(fc, "args", {}) or {}),
                                )
                            )
            if calls:
                yield LLMEvent(type="tool_calls", tool_calls=calls)
            yield LLMEvent(type="done", finish_reason="stop")
        except Exception as exc:
            yield LLMEvent(type="error", error=f"Gemini error: {exc}")
