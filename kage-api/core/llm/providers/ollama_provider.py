"""Ollama provider — local models with native tool-calling + streaming."""

from __future__ import annotations

import json
from typing import Iterator, Optional

from core import config
from core.llm.base import LLMProvider, to_ollama_messages
from core.runtime import CancelToken
from core.schemas import LLMEvent, Message, ToolCall, ToolSpec, new_id

try:
    import ollama

    _OLLAMA_IMPORT = True
except Exception:  # pragma: no cover
    _OLLAMA_IMPORT = False


# Ollama model families that support native tool-calling (used as a fallback
# when `ollama show` doesn't expose a capabilities list).
_TOOL_CAPABLE_HINTS = (
    "llama3.1",
    "llama3.2",
    "llama3.3",
    "qwen3",
    "qwen2.5",
    "mistral-nemo",
    "mistral-large",
    "mistral-small",
    "firefunction",
    "command-r",
    "hermes3",
    "granite3",
    "smollm2",
)

# Models with a hidden reasoning phase; thinking is kept on (quality) but returned
# in a separate field so it never appears in the user-facing answer.
_REASONING_MODEL_HINTS = ("qwen3", "deepseek-r1", "deepseek-v", "magistral", "phi4-reasoning", "r1")


class OllamaProvider(LLMProvider):
    name = "ollama"

    _tool_cache: dict[str, bool] = {}

    def _client(self):
        base = config.provider_config("ollama").get("base_url") or "http://localhost:11434"
        return ollama.Client(host=base)

    def supports_tools(self, model: str) -> bool:
        if not model or not _OLLAMA_IMPORT:
            return False
        if model in self._tool_cache:
            return self._tool_cache[model]
        result = False
        try:
            info = self._client().show(model)
            caps = None
            if isinstance(info, dict):
                caps = info.get("capabilities")
            else:
                caps = getattr(info, "capabilities", None)
            if caps:
                result = "tools" in [str(c).lower() for c in caps]
            else:
                low = model.lower()
                result = any(h in low for h in _TOOL_CAPABLE_HINTS)
        except Exception:
            low = model.lower()
            result = any(h in low for h in _TOOL_CAPABLE_HINTS)
        self._tool_cache[model] = result
        return result

    def available(self) -> bool:
        if not _OLLAMA_IMPORT:
            return False
        try:
            self._client().list()
            return True
        except Exception:
            return False

    def catalog_entries(self, *, tools_only: bool = False) -> list[dict]:
        if not _OLLAMA_IMPORT:
            return []
        try:
            data = self._client().list()
        except Exception:
            return []

        # ollama client may return a dict OR a pydantic ListResponse object.
        raw_models = None
        if isinstance(data, dict):
            raw_models = data.get("models")
        else:
            raw_models = getattr(data, "models", None)
        if not raw_models:
            return []

        names: list[str] = []
        for m in raw_models:
            name = None
            if isinstance(m, dict):
                name = m.get("model") or m.get("name")
            else:
                name = getattr(m, "model", None) or getattr(m, "name", None)
            if name:
                names.append(str(name))

        out: list[dict] = []
        for mid in names:
            tools_ok = self.supports_tools(mid)
            if tools_only and not tools_ok:
                continue
            out.append(
                {
                    "id": mid,
                    "supports_tools": tools_ok,
                    "parameters": ["tools"] if tools_ok else [],
                }
            )
        return out

    def list_models(self, *, tools_only: bool = False) -> list[str]:
        return [m["id"] for m in self.catalog_entries(tools_only=tools_only)]

    def stream(
        self,
        messages: list[Message],
        *,
        model: str,
        tools: Optional[list[ToolSpec]] = None,
        temperature: float = 0.7,
        cancel: Optional[CancelToken] = None,
    ) -> Iterator[LLMEvent]:
        if not _OLLAMA_IMPORT:
            yield LLMEvent(type="error", error="Ollama not installed (pip install ollama)")
            return

        payload_msgs = to_ollama_messages(messages)
        kwargs: dict = {
            "model": model,
            "messages": payload_msgs,
            "stream": True,
            "options": {"temperature": temperature, "num_ctx": 8192},
        }
        # For reasoning models (qwen3, deepseek-r1, …) keep thinking ENABLED so the
        # agent loop reasons and picks tools correctly, but ask Ollama to return the
        # reasoning in a separate `thinking` field (which we ignore below) instead of
        # in the answer. This preserves quality on small models while keeping the
        # chain-of-thought out of the user-visible reply. Non-reasoning models
        # (llava, medllama2) are left untouched.
        if any(h in (model or "").lower() for h in _REASONING_MODEL_HINTS):
            kwargs["think"] = True
        if tools:
            kwargs["tools"] = [t.to_openai_tool() for t in tools]

        # Strip any <think>…</think> that still slips into content (stateful across
        # chunks) so reasoning never reaches the user.
        in_think = False

        def _strip_think(text: str) -> str:
            nonlocal in_think
            out: list[str] = []
            i = 0
            while i < len(text):
                if not in_think:
                    start = text.find("<think>", i)
                    if start == -1:
                        out.append(text[i:])
                        break
                    out.append(text[i:start])
                    i = start + 7
                    in_think = True
                else:
                    end = text.find("</think>", i)
                    if end == -1:
                        break
                    i = end + 8
                    in_think = False
            return "".join(out)

        try:
            client = self._client()

            def _open_stream():
                try:
                    return client.chat(**kwargs)
                except TypeError:
                    # Older ollama-python without the `think` kwarg.
                    kwargs.pop("think", None)
                    return client.chat(**kwargs)

            collected_calls: list[ToolCall] = []
            for chunk in _open_stream():
                if cancel and cancel.is_set():
                    break
                # ollama returns ChatResponse objects (dict-like via .get).
                msg = chunk.get("message", {}) or {}
                content = _strip_think(msg.get("content") or "")
                if content:
                    yield LLMEvent(type="text", text=content)
                calls = msg.get("tool_calls") or []
                for call in calls:
                    fn = (call or {}).get("function", {})
                    args = fn.get("arguments")
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except Exception:
                            args = {"_raw": args}
                    collected_calls.append(
                        ToolCall(
                            id=new_id("call"),
                            name=fn.get("name", ""),
                            arguments=args or {},
                        )
                    )
            if collected_calls:
                yield LLMEvent(type="tool_calls", tool_calls=collected_calls)
            yield LLMEvent(type="done", finish_reason="stop")
        except Exception as exc:
            yield LLMEvent(type="error", error=f"Ollama error: {exc}")
