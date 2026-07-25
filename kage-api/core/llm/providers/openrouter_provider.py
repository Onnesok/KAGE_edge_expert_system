"""OpenRouter / OpenAI-compatible provider.

One API key unlocks OpenAI, Anthropic, Google, DeepSeek, etc. via OpenRouter.
Also works against any OpenAI-compatible endpoint by changing base_url.
"""

from __future__ import annotations

import json
import time
import urllib.request
from typing import Iterator, Optional

from core import config
from core.llm.base import LLMProvider, to_openai_messages
from core.runtime import CancelToken
from core.schemas import LLMEvent, Message, ToolCall, ToolSpec, new_id

try:
    from openai import OpenAI

    _OPENAI_IMPORT = True
except Exception:  # pragma: no cover
    _OPENAI_IMPORT = False


class OpenRouterProvider(LLMProvider):
    name = "openrouter"

    # Cache of the public model catalog: [{id, supports_tools}] + fetch time.
    _catalog: list[dict] = []
    _catalog_ts: float = 0.0
    _CATALOG_TTL = 3600.0  # 1 hour

    def _client(self):
        cfg = config.provider_config("openrouter")
        base_url = cfg.get("base_url") or "https://openrouter.ai/api/v1"
        return OpenAI(
            api_key=config.api_key("openrouter") or "missing",
            base_url=base_url,
            default_headers={
                "HTTP-Referer": "https://kage.local",
                "X-Title": "KAGE Agent",
            },
        )

    def available(self) -> bool:
        return _OPENAI_IMPORT and bool(config.api_key("openrouter"))

    @classmethod
    def _fetch_catalog(cls) -> list[dict]:
        """Fetch the PUBLIC OpenRouter model catalog (no API key required).

        Returns [{id, supports_tools}]. Cached for _CATALOG_TTL seconds.
        """
        now = time.time()
        if cls._catalog and (now - cls._catalog_ts) < cls._CATALOG_TTL:
            return cls._catalog
        base = (
            config.provider_config("openrouter").get("base_url")
            or "https://openrouter.ai/api/v1"
        ).rstrip("/")
        url = f"{base}/models"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "KAGE"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode())
            out: list[dict] = []
            for m in data.get("data", []):
                mid = m.get("id")
                if not mid:
                    continue
                params = list(m.get("supported_parameters") or [])
                supports_tools = "tools" in params or "tool_choice" in params
                out.append(
                    {
                        "id": mid,
                        "supports_tools": supports_tools,
                        "parameters": params,
                    }
                )
            out.sort(key=lambda x: x["id"])
            if out:
                cls._catalog = out
                cls._catalog_ts = now
            return out
        except Exception:
            return cls._catalog

    def catalog_entries(self, *, tools_only: bool = False) -> list[dict]:
        live = self._fetch_catalog()
        out: list[dict] = []
        seen: set[str] = set()
        for entry in live:
            mid = entry["id"]
            if mid in seen:
                continue
            if tools_only and not entry.get("supports_tools"):
                continue
            seen.add(mid)
            out.append(
                {
                    "id": mid,
                    "supports_tools": bool(entry.get("supports_tools")),
                    "parameters": list(entry.get("parameters") or []),
                }
            )
        return out

    def list_models(self, *, tools_only: bool = False) -> list[str]:
        return [m["id"] for m in self.catalog_entries(tools_only=tools_only)]

    def supports_tools(self, model: str) -> bool:
        for m in self._fetch_catalog():
            if m["id"] == model:
                return bool(m["supports_tools"])
        return False

    def stream(
        self,
        messages: list[Message],
        *,
        model: str,
        tools: Optional[list[ToolSpec]] = None,
        temperature: float = 0.7,
        cancel: Optional[CancelToken] = None,
    ) -> Iterator[LLMEvent]:
        if not _OPENAI_IMPORT:
            yield LLMEvent(type="error", error="openai package not installed")
            return
        if not config.api_key("openrouter"):
            yield LLMEvent(type="error", error="OpenRouter API key not configured")
            return

        kwargs: dict = {
            "model": model,
            "messages": to_openai_messages(messages),
            "temperature": temperature,
            "stream": True,
        }
        if tools:
            kwargs["tools"] = [t.to_openai_tool() for t in tools]
            kwargs["tool_choice"] = "auto"

        # Accumulate streamed tool_call deltas keyed by index.
        acc: dict[int, dict] = {}
        try:
            client = self._client()
            for chunk in client.chat.completions.create(**kwargs):
                if cancel and cancel.is_set():
                    break
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if getattr(delta, "content", None):
                    yield LLMEvent(type="text", text=delta.content)
                for tc in getattr(delta, "tool_calls", None) or []:
                    idx = tc.index or 0
                    slot = acc.setdefault(idx, {"id": "", "name": "", "args": ""})
                    if tc.id:
                        slot["id"] = tc.id
                    if tc.function and tc.function.name:
                        slot["name"] = tc.function.name
                    if tc.function and tc.function.arguments:
                        slot["args"] += tc.function.arguments

            calls: list[ToolCall] = []
            for _, slot in sorted(acc.items()):
                if not slot.get("name"):
                    continue
                try:
                    args = json.loads(slot["args"]) if slot["args"] else {}
                except Exception:
                    args = {"_raw": slot["args"]}
                calls.append(
                    ToolCall(id=slot["id"] or new_id("call"), name=slot["name"], arguments=args)
                )
            if calls:
                yield LLMEvent(type="tool_calls", tool_calls=calls)
            yield LLMEvent(type="done", finish_reason="stop")
        except Exception as exc:
            yield LLMEvent(type="error", error=f"OpenRouter error: {exc}")
