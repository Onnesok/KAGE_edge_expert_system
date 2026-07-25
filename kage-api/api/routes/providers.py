"""LLM providers — inspect, hybrid routing, set models (keys live in .env)."""

from __future__ import annotations

from fastapi import APIRouter

from core import config
from core.llm import registry as llm_registry

router = APIRouter()

_TASK_KINDS = ("main", "router", "vision", "medical")
_VALID_PROVIDERS = ("ollama", "gemini", "openrouter", "nvidia")


_CLOUD_PROVIDERS = frozenset({"openrouter", "nvidia"})


def _refresh_provider_catalog(name: str) -> None:
    if name == "nvidia":
        from core.llm.providers.nvidia_provider import NvidiaProvider

        NvidiaProvider._catalog = []
        NvidiaProvider._catalog_ts = 0.0
    elif name == "openrouter":
        from core.llm.providers.openrouter_provider import OpenRouterProvider

        OpenRouterProvider._catalog = []
        OpenRouterProvider._catalog_ts = 0.0


def _sanitize_routing(routing: dict) -> dict:
    """Fix invalid cross-provider model IDs before returning to the UI."""
    out: dict = {}
    for kind in _TASK_KINDS:
        slot = dict(routing.get(kind) or {})
        provider = (slot.get("provider") or "ollama").strip().lower()
        model = (slot.get("model") or "").strip()
        if provider in _VALID_PROVIDERS:
            model = llm_registry.validate_routing_slot(provider, model, kind)
        out[kind] = {"provider": provider, "model": model}
    return out


@router.get("/api/providers")
def get_providers(include_models: bool = False):
    status = llm_registry.provider_status()
    routing = _sanitize_routing(config.routing())
    models: dict = {}
    model_counts: dict = {}
    if include_models:
        for name in status:
            entries = llm_registry.models_detail(
                name, tools_only=(name in _CLOUD_PROVIDERS)
            )
            models[name] = entries
            model_counts[name] = {
                "shown": len(entries),
                "tools_only": name in _CLOUD_PROVIDERS,
            }
    return {
        "active": config.active(),
        "routing": routing,
        "status": status,
        "settings": config.public_settings()["providers"],
        "selected": {name: config.selected_models(name) for name in status},
        "models": models,
        "model_counts": model_counts,
        "defaults": config.PROVIDER_DEFAULT_MODELS,
        "active_supports_tools": llm_registry.active_supports_tools(),
    }


@router.get("/api/providers/{name}/models")
def list_models(name: str, all_models: bool = False, refresh: bool = False):
    """Full model catalog for one provider. Cloud = tool-capable only unless all_models=true."""
    name = (name or "").strip().lower()
    if name not in _VALID_PROVIDERS:
        return {"ok": False, "error": f"Unknown provider: {name}"}
    if refresh:
        _refresh_provider_catalog(name)
    tools_only = name in _CLOUD_PROVIDERS and not all_models
    entries = llm_registry.models_detail(name, tools_only=tools_only)
    return {
        "ok": True,
        "provider": name,
        "tools_only": tools_only,
        "count": len(entries),
        "models": entries,
        "selected": config.selected_models(name),
    }

@router.post("/api/providers")
def update_routing(payload: dict):
    """Update hybrid per-task routing and/or apply a provider to all tasks.

    Preferred payload (hybrid):
      { "routing": { "main": {"provider":"openrouter","model":"openai/gpt-4o-mini"}, ... } }

    Compat payload (single provider for all tasks):
      { "provider": "openrouter", "main_model": "...", ... }
    """
    routing_in = payload.get("routing")
    patch: dict = {}

    if isinstance(routing_in, dict) and routing_in:
        new_routing: dict = {}
        for kind in _TASK_KINDS:
            slot = routing_in.get(kind) or {}
            provider = (slot.get("provider") or "").strip().lower()
            model = (slot.get("model") or "").strip()
            if provider not in _VALID_PROVIDERS:
                # Keep existing for this kind.
                existing = config.task_route(kind)
                new_routing[kind] = existing
                continue
            if not model:
                model = config.default_model(provider, kind)
            model = llm_registry.validate_routing_slot(provider, model, kind)
            new_routing[kind] = {"provider": provider, "model": model}
        patch["routing"] = new_routing
        # Keep active.provider aligned with the main task for status banners.
        main_prov = new_routing.get("main", {}).get("provider")
        if main_prov:
            patch["active"] = {"provider": main_prov}
            # Also mirror models under that provider for legacy selected_models.
            provider_models = {}
            for kind in _TASK_KINDS:
                slot = new_routing.get(kind) or {}
                if slot.get("provider") == main_prov and slot.get("model"):
                    provider_models[f"{kind}_model"] = slot["model"]
            if provider_models:
                patch["providers"] = {main_prov: provider_models}
    else:
        # Compat: set one provider (+ optional models) across all tasks.
        # If routing was also partially sent, prefer per-task providers from it.
        provider = (payload.get("provider") or "").strip().lower()
        if not provider:
            provider = (config.active().get("provider") or "ollama").lower()
        if provider not in _VALID_PROVIDERS:
            return {"ok": False, "error": f"Unknown provider: {provider}"}

        defaults = config.PROVIDER_DEFAULT_MODELS.get(provider, {})
        new_routing = {}
        for kind in _TASK_KINDS:
            key = f"{kind}_model"
            # Allow hybrid even on flat payloads if routing[kind] is present.
            slot = (payload.get("routing") or {}).get(kind) if isinstance(payload.get("routing"), dict) else None
            if isinstance(slot, dict) and (slot.get("provider") or "").strip().lower() in _VALID_PROVIDERS:
                p = str(slot["provider"]).strip().lower()
                m = (slot.get("model") or "").strip() or config.default_model(p, kind)
                m = llm_registry.validate_routing_slot(p, m, kind)
                new_routing[kind] = {"provider": p, "model": m}
            else:
                model = (payload.get(key) or "").strip() or defaults.get(key) or config.default_model(provider, kind)
                model = llm_registry.validate_routing_slot(provider, model, kind)
                new_routing[kind] = {"provider": provider, "model": model}
        patch = {
            "active": {"provider": new_routing["main"]["provider"]},
            "routing": new_routing,
            "providers": {
                provider: {f"{k}_model": new_routing[k]["model"] for k in _TASK_KINDS
                           if new_routing[k]["provider"] == provider}
            },
        }

    # Always accept Ollama base_url when provided.
    if payload.get("base_url"):
        patch.setdefault("providers", {}).setdefault("ollama", {})["base_url"] = payload["base_url"]

    config.update(patch)
    return {
        "ok": True,
        "active": config.active(),
        "routing": config.routing(),
    }


@router.post("/api/providers/key")
def set_key(payload: dict):
    """Update non-secret provider settings (base_url). API keys stay in .env."""
    provider = (payload.get("provider") or "").strip()
    if not provider:
        return {"ok": False, "error": "provider required"}
    patch: dict = {"providers": {provider: {}}}
    if payload.get("base_url"):
        patch["providers"][provider]["base_url"] = payload["base_url"]
    if not patch["providers"][provider]:
        return {"ok": False, "error": "Nothing to update (API keys go in .env)"}
    config.update(patch)
    return {"ok": True, "settings": config.public_settings()["providers"].get(provider)}
