"""Layered configuration for the KAGE agentic core.

Precedence (low -> high):
  1. hard defaults in this file
  2. environment variables / .env (repo root)
  3. web-editable overrides persisted to core/data/settings.json

Secrets (API keys) are stored server-side and never returned to the browser in
full — `public_settings()` masks them.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Optional

CORE_DIR = Path(__file__).resolve().parent
DATA_DIR = CORE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_PATH = DATA_DIR / "settings.json"
REPO_ROOT = CORE_DIR.parent.parent

# Load repo-root .env before any api_key() lookup (main.py also loads this).
try:
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
except ImportError:
    pass

_lock = threading.RLock()
_cache: dict[str, Any] | None = None

# Per-provider default model IDs. Used for seeding and as fallback when a
# stored selection is missing or invalid for the active provider.
PROVIDER_DEFAULT_MODELS: dict[str, dict[str, str]] = {
    "ollama": {
        "main_model": "qwen3:4b",
        "router_model": "qwen3:4b",
        "vision_model": "llava:latest",
        "medical_model": "medllama2:7b",
    },
    "gemini": {
        "main_model": "gemini-2.5-flash",
        "router_model": "gemini-2.5-flash",
        "vision_model": "gemini-2.5-flash",
        "medical_model": "gemini-2.5-flash",
    },
    "openrouter": {
        "main_model": "openai/gpt-4o-mini",
        "router_model": "openai/gpt-4o-mini",
        "vision_model": "openai/gpt-4o-mini",
        "medical_model": "openai/gpt-4o-mini",
    },
    "nvidia": {
        "main_model": "meta/llama-3.1-8b-instruct",
        "router_model": "meta/llama-3.1-8b-instruct",
        "vision_model": "meta/llama-3.1-8b-instruct",
        "medical_model": "meta/llama-3.1-8b-instruct",
    },
}

# One-time remap when persisted settings still reference removed Ollama tags.
_STALE_OLLAMA_MODELS: dict[str, str] = {
    "llama3": "qwen3:4b",
    "llama3:latest": "qwen3:4b",
    "llava:7b": "llava:latest",
    "llava:7b-v1.6": "llava:latest",
}

MODEL_KIND_KEYS = ("main_model", "router_model", "vision_model", "medical_model")
TASK_KINDS = ("main", "router", "vision", "medical")


def _default_routing() -> dict[str, dict[str, str]]:
    """Hybrid ecosystem: each task picks its own provider + model."""
    provider = _env("KAGE_PROVIDER", default="ollama")
    out: dict[str, dict[str, str]] = {}
    for kind in TASK_KINDS:
        defaults = PROVIDER_DEFAULT_MODELS.get(provider) or PROVIDER_DEFAULT_MODELS["ollama"]
        out[kind] = {
            "provider": provider,
            "model": defaults.get(f"{kind}_model") or defaults["main_model"],
        }
    # Env overrides for ollama-era defaults when still on ollama.
    if provider == "ollama":
        if _env("KAGE_MAIN_MODEL"):
            out["main"]["model"] = _env("KAGE_MAIN_MODEL")
        if _env("KAGE_ROUTER_MODEL"):
            out["router"]["model"] = _env("KAGE_ROUTER_MODEL")
        if _env("OLLAMA_VISION_MODEL"):
            out["vision"]["model"] = _env("OLLAMA_VISION_MODEL")
        if _env("OLLAMA_MEDICAL_MODEL"):
            out["medical"]["model"] = _env("OLLAMA_MEDICAL_MODEL")
    return out


# --------------------------------------------------------------------------- #
# Defaults
# --------------------------------------------------------------------------- #
def _env(*names: str, default: str = "") -> str:
    for name in names:
        val = os.getenv(name)
        if val:
            return val.strip()
    return default


def _default_settings() -> dict[str, Any]:
    """Defaults sourced from env/.env where available."""
    ollama_defaults = dict(PROVIDER_DEFAULT_MODELS["ollama"])
    # Allow env overrides for the ollama defaults only (legacy env names).
    if _env("KAGE_MAIN_MODEL"):
        ollama_defaults["main_model"] = _env("KAGE_MAIN_MODEL")
    if _env("KAGE_ROUTER_MODEL"):
        ollama_defaults["router_model"] = _env("KAGE_ROUTER_MODEL")
    if _env("OLLAMA_VISION_MODEL"):
        ollama_defaults["vision_model"] = _env("OLLAMA_VISION_MODEL")
    if _env("OLLAMA_MEDICAL_MODEL"):
        ollama_defaults["medical_model"] = _env("OLLAMA_MEDICAL_MODEL")

    gemini_defaults = dict(PROVIDER_DEFAULT_MODELS["gemini"])
    gemini_web = _env("GEMINI_WEB_MODEL", default="gemini-2.5-flash")
    if gemini_web:
        for k in MODEL_KIND_KEYS:
            gemini_defaults[k] = gemini_web

    openrouter_defaults = dict(PROVIDER_DEFAULT_MODELS["openrouter"])
    nvidia_defaults = dict(PROVIDER_DEFAULT_MODELS["nvidia"])

    return {
        # Only the active provider name lives here (compat / default seed).
        # Per-task hybrid routing lives under `routing`.
        "active": {
            "provider": _env("KAGE_PROVIDER", default="ollama"),
        },
        # Hybrid ecosystem: each agent task uses its own provider + model.
        "routing": _default_routing(),
        # Per-provider connection + catalog favourites. Keys fall back to env at read time.
        "providers": {
            "ollama": {
                "base_url": _env("OLLAMA_BASE_URL", default="http://localhost:11434"),
                "api_key": "",  # not used
                "models": [],  # live catalog from ollama list
                **ollama_defaults,
            },
            "gemini": {
                "base_url": "",
                "api_key": _env("GEMINI_API_KEY"),
                "models": [
                    gemini_web,
                    "gemini-2.0-flash",
                    "gemini-1.5-pro",
                ],
                **gemini_defaults,
            },
            "openrouter": {
                "base_url": _env(
                    "OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1"
                ),
                "api_key": _env("OPENROUTER_API_KEY", "OPENAI_API_KEY"),
                # Curated favourites (shown first); the full live catalog is fetched
                # from OpenRouter's public /models endpoint at runtime.
                "models": [
                    "openai/gpt-4o-mini",
                    "openai/gpt-4o",
                    "anthropic/claude-3.5-sonnet",
                    "anthropic/claude-3.5-haiku",
                    "google/gemini-2.0-flash-001",
                    "deepseek/deepseek-chat",
                    "meta-llama/llama-3.3-70b-instruct",
                    "qwen/qwen-2.5-72b-instruct",
                    "mistralai/mistral-nemo",
                ],
                **openrouter_defaults,
            },
            "nvidia": {
                "base_url": _env(
                    "NVIDIA_BASE_URL", default="https://integrate.api.nvidia.com/v1"
                ),
                "api_key": _env("NVIDIA_API_KEY", "NVAPI_KEY"),
                "models": [
                    "meta/llama-3.1-8b-instruct",
                    "meta/llama-3.3-70b-instruct",
                    "nvidia/nemotron-mini-4b-instruct",
                    "nvidia/nemotron-3-nano-30b-a3b",
                    "mistralai/mistral-large",
                    "mistralai/mixtral-8x7b-instruct-v0.1",
                    "qwen/qwen3-next-80b-a3b-instruct",
                    "deepseek-ai/deepseek-v4-pro",
                ],
                **nvidia_defaults,
            },
        },
        # Agent loop behaviour.
        "agent": {
            "max_steps": int(_env("KAGE_MAX_STEPS", default="16") or 16),
            "step_timeout": float(_env("KAGE_STEP_TIMEOUT", default="120") or 120),
            "tool_timeout": float(_env("KAGE_TOOL_TIMEOUT", default="60") or 60),
            "on_busy": _env("KAGE_ON_BUSY", default="reject"),  # reject|interrupt|queue
            "ws_disconnect": _env(
                "KAGE_WS_DISCONNECT", default="finish"
            ),  # finish|cancel
            "persona": "",
        },
        # Tool permission policy (agent proposes, host decides).
        # Per-tool overrides live under "tools"; "default" is the fallback.
        "permissions": {
            "default": "auto",  # auto|ask|deny
            "tools": {
                "write_file": "ask",
                # Flask Playwright browser (:5000) — auto so "use MCP browser" works
                "open_browser": "auto",
                "browser_search": "auto",
                "playwright_navigate": "auto",
                "playwright_snapshot": "auto",
                "playwright_click": "auto",
                "playwright_type": "auto",
                "playwright_press_key": "auto",
                "playwright_screenshot": "auto",
                "playwright_close": "auto",
            },
        },
        # MCP servers: [{name, transport, command|url, args, env, enabled}]
        "mcp_servers": [],
        # Enabled skills (by name). Empty list -> all installed skills active.
        "skills": {"enabled": None},
        # Search
        "search": {
            "tavily_api_key": _env("KAGE_TAVILY_API_KEY", "TAVILY_API_KEY"),
        },
    }


# --------------------------------------------------------------------------- #
# Load / save
# --------------------------------------------------------------------------- #
def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, val in (override or {}).items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], val)
        else:
            out[key] = val
    return out


def load() -> dict[str, Any]:
    global _cache
    with _lock:
        if _cache is not None:
            return _cache
        settings = _default_settings()
        if SETTINGS_PATH.exists():
            try:
                stored = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                settings = _deep_merge(settings, stored)
            except Exception:
                pass
        settings = _migrate_legacy_active_models(settings)
        settings = _migrate_stale_ollama_models(settings)
        settings = _ensure_routing(settings)
        _cache = settings
        return _cache


def _migrate_legacy_active_models(settings: dict[str, Any]) -> dict[str, Any]:
    """Move model IDs from the old shared `active` block into providers + routing.

    Older builds stored main/router/vision/medical under `active`, which caused
    OpenRouter to receive `llama3`. One-time in-memory migration keeps user choices.
    """
    active = dict(settings.get("active") or {})
    provider = (active.get("provider") or "ollama").lower()
    providers = dict(settings.get("providers") or {})
    cfg = dict(providers.get(provider) or {})
    moved = False
    for key in MODEL_KIND_KEYS:
        legacy = (active.get(key) or "").strip()
        if legacy and not (cfg.get(key) or "").strip():
            cfg[key] = legacy
            moved = True
        active.pop(key, None)
    if moved:
        providers[provider] = cfg
        settings["providers"] = providers
    settings["active"] = {"provider": provider}
    return settings


def _migrate_stale_ollama_models(settings: dict[str, Any]) -> dict[str, Any]:
    """Remap removed local tags (llama3, llava:7b) to the user's current Ollama pulls."""
    providers = dict(settings.get("providers") or {})
    ollama = dict(providers.get("ollama") or {})
    for key in MODEL_KIND_KEYS:
        val = (ollama.get(key) or "").strip()
        if val in _STALE_OLLAMA_MODELS:
            ollama[key] = _STALE_OLLAMA_MODELS[val]
    if ollama:
        providers["ollama"] = ollama
        settings["providers"] = providers

    routing = dict(settings.get("routing") or {})
    for kind in TASK_KINDS:
        slot = dict(routing.get(kind) or {})
        if (slot.get("provider") or "").lower() == "ollama":
            model = (slot.get("model") or "").strip()
            if model in _STALE_OLLAMA_MODELS:
                slot["model"] = _STALE_OLLAMA_MODELS[model]
                routing[kind] = slot
    if routing:
        settings["routing"] = routing
    return settings


def _ensure_routing(settings: dict[str, Any]) -> dict[str, Any]:
    """Ensure `routing` exists, seeded from active provider + per-provider models."""
    routing = dict(settings.get("routing") or {})
    provider = (settings.get("active") or {}).get("provider") or "ollama"
    providers = settings.get("providers") or {}
    changed = False
    for kind in TASK_KINDS:
        slot = dict(routing.get(kind) or {})
        if not slot.get("provider") or not slot.get("model"):
            cfg = providers.get(provider) or {}
            defaults = PROVIDER_DEFAULT_MODELS.get(provider) or PROVIDER_DEFAULT_MODELS["ollama"]
            model_key = f"{kind}_model"
            slot = {
                "provider": (slot.get("provider") or provider).lower(),
                "model": (slot.get("model") or cfg.get(model_key) or defaults.get(model_key) or defaults["main_model"]),
            }
            routing[kind] = slot
            changed = True
        else:
            routing[kind] = {
                "provider": str(slot["provider"]).lower(),
                "model": str(slot["model"]).strip(),
            }
    if changed or "routing" not in settings:
        settings["routing"] = routing
    return settings


def _sanitize_for_persist(settings: dict[str, Any]) -> dict[str, Any]:
    """Return a copy safe to write to disk.

    Secrets (API keys) live ONLY in .env — never persist them to settings.json.
    Provider `models` catalogs are derived from code defaults + live APIs, so we
    don't freeze them. Per-task routing and provider base_url ARE kept.
    """
    import copy

    out = copy.deepcopy(settings)
    active = out.get("active") or {}
    out["active"] = {"provider": (active.get("provider") or "ollama")}
    for _name, cfg in (out.get("providers") or {}).items():
        if isinstance(cfg, dict):
            cfg.pop("api_key", None)
            cfg.pop("models", None)
    if isinstance(out.get("search"), dict):
        out["search"].pop("tavily_api_key", None)
    return out


def _persist(settings: dict[str, Any]) -> None:
    try:
        SETTINGS_PATH.write_text(
            json.dumps(_sanitize_for_persist(settings), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


def update(patch: dict[str, Any]) -> dict[str, Any]:
    """Deep-merge a patch into the persisted settings and return the new state."""
    with _lock:
        current = load()
        merged = _deep_merge(current, patch or {})
        merged = _migrate_legacy_active_models(merged)
        merged = _migrate_stale_ollama_models(merged)
        merged = _ensure_routing(merged)
        globals()["_cache"] = merged
        _persist(merged)
        return merged


def reload() -> dict[str, Any]:
    with _lock:
        globals()["_cache"] = None
        try:
            from core.llm.providers.nvidia_provider import NvidiaProvider
            from core.llm.providers.openrouter_provider import OpenRouterProvider

            NvidiaProvider._catalog = []
            NvidiaProvider._catalog_ts = 0.0
            OpenRouterProvider._catalog = []
            OpenRouterProvider._catalog_ts = 0.0
        except Exception:
            pass
        return load()


# --------------------------------------------------------------------------- #
# Convenience accessors
# --------------------------------------------------------------------------- #
def active() -> dict[str, Any]:
    """Compat view: default provider + main-task model (for banners / older UI)."""
    route = routing()
    main = route.get("main") or {}
    provider = (main.get("provider") or load().get("active", {}).get("provider") or "ollama").lower()
    return {
        "provider": provider,
        "main_model": main.get("model") or default_model(provider, "main"),
        "router_model": (route.get("router") or {}).get("model") or default_model(provider, "router"),
        "vision_model": (route.get("vision") or {}).get("model") or default_model(provider, "vision"),
        "medical_model": (route.get("medical") or {}).get("model") or default_model(provider, "medical"),
    }


def routing() -> dict[str, dict[str, str]]:
    """Per-task hybrid routing: {main|router|vision|medical: {provider, model}}."""
    s = load()
    s = _ensure_routing(s)
    return {k: dict(v) for k, v in (s.get("routing") or {}).items()}


def task_route(kind: str) -> dict[str, str]:
    """Return {provider, model} for a task kind."""
    kind = kind if kind in TASK_KINDS else "main"
    slot = routing().get(kind) or {}
    provider = (slot.get("provider") or "ollama").lower()
    model = (slot.get("model") or "").strip() or default_model(provider, kind)
    return {"provider": provider, "model": model}


def selected_models(provider: Optional[str] = None) -> dict[str, str]:
    """Return the four selected model IDs for a provider, with defaults filled in."""
    name = (provider or load().get("active", {}).get("provider") or "ollama").lower()
    defaults = dict(PROVIDER_DEFAULT_MODELS.get(name) or PROVIDER_DEFAULT_MODELS["ollama"])
    cfg = provider_config(name)
    # Prefer routing slots that use this provider.
    route = routing()
    out: dict[str, str] = {}
    for kind in TASK_KINDS:
        key = f"{kind}_model"
        slot = route.get(kind) or {}
        if (slot.get("provider") or "").lower() == name and slot.get("model"):
            out[key] = str(slot["model"]).strip()
        else:
            val = (cfg.get(key) or "").strip()
            out[key] = val or defaults[key]
    return out


def default_model(provider: str, kind: str = "main") -> str:
    """Default model id for a provider + kind."""
    name = (provider or "ollama").lower()
    defaults = PROVIDER_DEFAULT_MODELS.get(name) or PROVIDER_DEFAULT_MODELS["ollama"]
    key = f"{kind}_model" if not kind.endswith("_model") else kind
    if key == "main_model" or key not in defaults:
        key = f"{kind}_model" if kind in TASK_KINDS else "main_model"
    return defaults.get(key) or defaults["main_model"]


def agent() -> dict[str, Any]:
    return dict(load().get("agent", {}))


def provider_config(name: str) -> dict[str, Any]:
    return dict(load().get("providers", {}).get(name, {}))


def api_key(provider: str) -> str:
    """Resolve an API key: stored value, then env fallback."""
    stored = (provider_config(provider).get("api_key") or "").strip()
    if stored:
        return stored
    fallbacks = {
        "gemini": ("GEMINI_API_KEY",),
        "openrouter": ("OPENROUTER_API_KEY", "OPENAI_API_KEY"),
        "nvidia": ("NVIDIA_API_KEY", "NVAPI_KEY"),
    }
    return _env(*fallbacks.get(provider, ()))


def tavily_key() -> str:
    stored = (load().get("search", {}).get("tavily_api_key") or "").strip()
    return stored or _env("KAGE_TAVILY_API_KEY", "TAVILY_API_KEY")


def smithery_api_key() -> str:
    return _env("SMITHERY_API_KEY", "SMITHERY_KEY")


def permissions() -> dict[str, Any]:
    return dict(load().get("permissions", {}))


def mcp_servers() -> list[dict[str, Any]]:
    return list(load().get("mcp_servers", []) or [])


def set_mcp_servers(servers: list[dict[str, Any]]) -> dict[str, Any]:
    return update({"mcp_servers": servers})


# --------------------------------------------------------------------------- #
# Public (masked) view for the web UI
# --------------------------------------------------------------------------- #
def _mask(secret: str) -> str:
    secret = (secret or "").strip()
    if not secret:
        return ""
    if len(secret) <= 8:
        return "****"
    return f"{secret[:4]}…{secret[-4:]}"


def public_settings() -> dict[str, Any]:
    """Settings safe to send to the browser (keys masked, presence flagged)."""
    s = load()
    providers_public: dict[str, Any] = {}
    for name, cfg in s.get("providers", {}).items():
        key = api_key(name) if name != "ollama" else ""
        selected = selected_models(name)
        providers_public[name] = {
            "base_url": cfg.get("base_url", ""),
            "models": cfg.get("models", []),
            "has_key": bool(key) or name == "ollama",
            "key_preview": _mask(key),
            "local": name == "ollama",
            **selected,
        }
    return {
        "active": active(),
        "routing": routing(),
        "providers": providers_public,
        "agent": s.get("agent", {}),
        "permissions": s.get("permissions", {}),
        "mcp_servers": [
            {k: v for k, v in srv.items() if k != "env"}
            for srv in s.get("mcp_servers", [])
        ],
        "skills": s.get("skills", {}),
        "search": {"has_tavily_key": bool(tavily_key())},
    }
