"""NVIDIA NIM provider — OpenAI-compatible cloud inference.

Uses the NVIDIA integrate API (https://integrate.api.nvidia.com/v1).
Set NVIDIA_API_KEY in the repo-root .env (keys start with nvapi-).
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

_NIM_CHAT_PARAMS = (
    "tools",
    "tool_choice",
    "temperature",
    "max_tokens",
    "top_p",
    "stream",
)


class NvidiaProvider(LLMProvider):
    name = "nvidia"

    _catalog: list[dict] = []
    _catalog_ts: float = 0.0
    _CATALOG_TTL = 3600.0

    # Denylist of NON-chat / non-tool model families. Anything NOT matching these
    # is treated as an OpenAI-compatible chat model (tool-capable) on NIM.
    _NON_CHAT_FRAGMENTS = (
        # embeddings / retrieval / rerank
        "embed",
        "bge-",
        "rerank",
        "retriever",
        "nv-embed",
        "nemoretriever",
        "arctic-embed",
        "nvclip",
        # vision-only encoders / OCR / document parse / VLM-embed
        "deplot",
        "nemotron-parse",
        "/parse",
        "fuyu-",
        "kosmos-",
        "neva-",
        "vila",
        "-vl",
        "cosmos-reason",
        # image / video / diffusion
        "diffusion",
        "synthetic-video",
        # code-completion (not chat/tool agents)
        "starcoder",
        "codellama",
        "codestral",
        "codegemma",
        "deepseek-coder",
        "granite-34b-code",
        "granite-8b-code",
        "embedcode",
        # safety / guard / reward / moderation
        "reward",
        "nemoguard",
        "content-safety",
        "topic-control",
        "safety-guard",
        "guard-4",
        "llama-guard",
        "gliner",
        "ising-",
        # translation
        "riva-translate",
        # legacy base models (no chat template / tools)
        "llama2-",
        "recurrentgemma",
        "gemma-2b",
    )

    @classmethod
    def _model_supports_tools(cls, model_id: str) -> bool:
        """Denylist approach: every namespaced NIM model is a tool-capable chat
        model unless it matches a known non-chat family (embedders, guards,
        code-completion, vision-only, translation, legacy base models)."""
        mid = (model_id or "").strip().lower()
        if not mid or "/" not in mid:
            return False
        # Ollama-style IDs must never appear under NVIDIA.
        if mid in ("llama3", "llama3:latest", "llava:latest", "qwen3:8b", "medllama2:7b"):
            return False
        if any(frag in mid for frag in cls._NON_CHAT_FRAGMENTS):
            return False
        return True

    def _client(self):
        cfg = config.provider_config("nvidia")
        base_url = cfg.get("base_url") or "https://integrate.api.nvidia.com/v1"
        return OpenAI(
            api_key=config.api_key("nvidia") or "missing",
            base_url=base_url,
        )

    def available(self) -> bool:
        return _OPENAI_IMPORT and bool(config.api_key("nvidia"))

    @classmethod
    def _fetch_catalog(cls) -> list[dict]:
        now = time.time()
        if cls._catalog and (now - cls._catalog_ts) < cls._CATALOG_TTL:
            return cls._catalog
        key = config.api_key("nvidia")
        if not key:
            return cls._catalog
        base = (
            config.provider_config("nvidia").get("base_url")
            or "https://integrate.api.nvidia.com/v1"
        ).rstrip("/")
        url = f"{base}/models"
        try:
            req = urllib.request.Request(
                url,
                headers={"Authorization": f"Bearer {key}", "User-Agent": "KAGE"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode())
            out: list[dict] = []
            for m in data.get("data", []):
                mid = m.get("id")
                if not mid:
                    continue
                tools_ok = cls._model_supports_tools(mid)
                out.append(
                    {
                        "id": mid,
                        "supports_tools": tools_ok,
                        "parameters": list(_NIM_CHAT_PARAMS) if tools_ok else ["temperature"],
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
        """Live NIM catalog only — never mix in Ollama-style model names."""
        live = self._fetch_catalog()
        if not live and self.available():
            # Key present but fetch failed — expose configured favourites only.
            live = [
                {
                    "id": mid,
                    "supports_tools": self._model_supports_tools(mid),
                    "parameters": list(_NIM_CHAT_PARAMS),
                }
                for mid in (config.provider_config("nvidia").get("models") or [])
                if mid
            ]
        out: list[dict] = []
        seen: set[str] = set()
        for entry in live:
            mid = entry["id"]
            if mid in seen:
                continue
            seen.add(mid)
            if tools_only and not entry.get("supports_tools"):
                continue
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
        return self._model_supports_tools(model)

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
        if not config.api_key("nvidia"):
            yield LLMEvent(type="error", error="NVIDIA API key not configured (.env NVIDIA_API_KEY)")
            return
        if tools and not self.supports_tools(model):
            yield LLMEvent(
                type="error",
                error=f"Model '{model}' is not a tool-capable NVIDIA NIM chat model.",
            )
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
            yield LLMEvent(type="error", error=f"NVIDIA NIM error: {exc}")
