"""Provider registry + hybrid per-task model resolution."""

from __future__ import annotations

from typing import Optional

from core import config
from core.llm.base import LLMProvider
from core.llm.providers.gemini_provider import GeminiProvider
from core.llm.providers.nvidia_provider import NvidiaProvider
from core.llm.providers.ollama_provider import OllamaProvider
from core.llm.providers.openrouter_provider import OpenRouterProvider

_PROVIDERS: dict[str, LLMProvider] = {
    "ollama": OllamaProvider(),
    "gemini": GeminiProvider(),
    "openrouter": OpenRouterProvider(),
    "nvidia": NvidiaProvider(),
}


def get_provider(name: Optional[str] = None) -> LLMProvider:
    name = (name or config.active().get("provider") or "ollama").lower()
    return _PROVIDERS.get(name, _PROVIDERS["ollama"])


def all_providers() -> dict[str, LLMProvider]:
    return dict(_PROVIDERS)


def default_model(provider: str, kind: str = "main") -> str:
    return config.default_model(provider, kind)


def _looks_valid_for_provider(provider: str, model_id: str) -> bool:
    """Best-effort check that a model ID belongs to the given provider family."""
    mid = (model_id or "").strip()
    if not mid:
        return False
    name = (provider or "").lower()
    if name == "openrouter":
        if "/" not in mid:
            return False
        if mid.startswith(("llama", "llava", "medllama", "deepseek-r1", "qwen2.5:", "qwen3:")):
            return False
        return True
    if name == "nvidia":
        return "/" in mid
    if name == "gemini":
        return mid.startswith("gemini") or mid.startswith("models/gemini")
    if name == "ollama":
        if "/" in mid and not mid.startswith("hf.co/"):
            return False
        return True
    return True


def _validate_or_default(provider: str, model_id: str, kind: str) -> str:
    mid = (model_id or "").strip()
    if not mid or not _looks_valid_for_provider(provider, mid):
        return default_model(provider, kind)
    return mid


def resolve_task(kind: str = "main", *, route: str = "") -> tuple[LLMProvider, str, str]:
    """Resolve (provider, model_id, provider_name) for a task kind.

    Hybrid ecosystem: each task (main/router/vision/medical) can use a different
    provider + model. Falls back to provider defaults when the stored ID is invalid.
    """
    if kind == "medical" or route == "guarded_health":
        kind = "medical"
    elif kind not in ("main", "router", "vision", "medical"):
        kind = "main"

    slot = config.task_route(kind)
    provider_name = (slot.get("provider") or "ollama").lower()
    if provider_name not in _PROVIDERS:
        provider_name = "ollama"
    model = _validate_or_default(provider_name, slot.get("model") or "", kind)
    model = validate_routing_slot(provider_name, model, kind)
    return get_provider(provider_name), model, provider_name


def resolve_model(kind: str = "main", *, route: str = "") -> str:
    """Pick a model id for the given purpose (compat wrapper)."""
    _prov, model, _name = resolve_task(kind, route=route)
    return model


def provider_status() -> dict[str, dict]:
    active_provider = config.active().get("provider") or "ollama"
    status: dict[str, dict] = {}
    for name, prov in _PROVIDERS.items():
        try:
            avail = prov.available()
        except Exception:
            avail = False
        status[name] = {
            "available": avail,
            "active": name == active_provider,
            "local": name == "ollama",
            "tools_per_model": name == "ollama",
        }
    return status


def models_detail(name: str, *, tools_only: bool = False) -> list[dict]:
    """Return [{id, supports_tools, parameters}] for a provider catalog."""
    prov = _PROVIDERS.get(name)
    if not prov:
        return []
    if hasattr(prov, "catalog_entries"):
        try:
            return prov.catalog_entries(tools_only=tools_only)
        except Exception:
            pass
    # Fallback for providers without catalog_entries (ollama, gemini).
    try:
        ids = prov.list_models()
    except Exception:
        ids = []
    out: list[dict] = []
    for mid in ids:
        try:
            tools_ok = prov.supports_tools(mid)
        except Exception:
            tools_ok = name != "ollama"
        if tools_only and not tools_ok:
            continue
        params = ["tools", "tool_choice"] if tools_ok and name != "ollama" else (
            ["tools"] if tools_ok else []
        )
        out.append({"id": mid, "supports_tools": tools_ok, "parameters": params})
    return out


def validate_routing_slot(provider: str, model: str, kind: str) -> str:
    """Ensure model ID is valid for the provider; pick default if not."""
    provider = (provider or "ollama").lower()
    model = (model or "").strip()
    if not _looks_valid_for_provider(provider, model):
        return default_model(provider, kind)
    if provider in ("openrouter", "nvidia"):
        catalog = {m["id"] for m in models_detail(provider, tools_only=False)}
        if catalog and model not in catalog:
            return default_model(provider, kind)
        if provider in ("openrouter", "nvidia"):
            tool_ids = {m["id"] for m in models_detail(provider, tools_only=True)}
            if tool_ids and model not in tool_ids and kind in ("main", "router"):
                # Main/router need tools — pick first tool-capable model.
                tool_list = models_detail(provider, tools_only=True)
                if tool_list:
                    return tool_list[0]["id"]
    return model


def active_supports_tools() -> bool:
    """Whether the currently-selected main-task model can call tools."""
    try:
        prov, model, _ = resolve_task("main")
        return prov.supports_tools(model)
    except Exception:
        return False
