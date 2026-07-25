"""Layer 1 — thin, advisory route + model selection.

This is deliberately minimal: it only picks a route (for the UI badge + which
system prompt / model to use). It does NOT decide whether tools run — the agent
loop (Layer 2) owns that via native function-calling.

A tiny deterministic fallback exists ONLY for offline/degraded mode when the
router model is unavailable. This is the single non-LLM decision in the turn path
and is intentionally coarse.
"""

from __future__ import annotations

import json
import re
from typing import Optional

from core import prompts
from core.llm import registry as llm_registry
from core.runtime import CancelToken, run_blocking
from core.schemas import Message, RouteDecision


async def decide(user_input: str, *, cancel: Optional[CancelToken] = None) -> RouteDecision:
    # Hybrid: router task may use a different provider than the main agent.
    provider, model, _ = llm_registry.resolve_task("router")

    try:
        available = await run_blocking(provider.available)
    except Exception:
        available = False

    if not available:
        return _fallback(user_input)

    # `/no_think` disables qwen3-style hidden reasoning for this classification
    # step (it only needs to emit a tiny JSON route). Non-qwen models ignore it,
    # and any stray reasoning is stripped in `_parse`. This removes a full
    # reasoning pass from every turn without dropping the router LLM call.
    messages = [
        Message(role="system", content=prompts.ROUTER_SYSTEM + "\n/no_think"),
        Message(role="user", content=user_input),
    ]

    def _run() -> str:
        return provider.complete(messages, model=model, temperature=0)

    try:
        raw = await run_blocking(_run)
        decision = _parse(raw)
        if decision:
            return decision.normalized()
    except Exception:
        pass

    return _fallback(user_input)


def _parse(text: str) -> Optional[RouteDecision]:
    text = (text or "").strip()
    if not text:
        return None
    # Drop any residual <think>…</think> reasoning before locating the JSON.
    text = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None
    try:
        data = json.loads(match.group())
    except Exception:
        return None
    return RouteDecision(
        route=str(data.get("route") or "local_general"),
        model_hint=str(data.get("model_hint") or "main"),
        reasoning=str(data.get("reasoning") or ""),
    )


def _fallback(user_input: str) -> RouteDecision:
    """Coarse offline-only heuristic. Not used when the router model is up."""
    text = (user_input or "").lower()
    checks = [
        ("visual_vlm", ("camera", "see", "look", "photo", "picture", "what am i")),
        ("environmental", ("temperature", "humidity", "air quality", "sensor", "co2", "pm2")),
        ("guarded_health", ("pain", "symptom", "medicine", "medication", "sick", "doctor", "blood pressure")),
        ("web_grounded", ("search online", "search the web", "latest news", "current price", "look up online")),
        ("dashboard_control", ("turn on", "turn off", "start camera", "stop camera", "control")),
    ]
    for route, keywords in checks:
        if any(k in text for k in keywords):
            hint = "vision" if route == "visual_vlm" else "medical" if route == "guarded_health" else "main"
            return RouteDecision(route=route, model_hint=hint, reasoning="offline fallback")
    return RouteDecision(route="local_general", model_hint="main", reasoning="offline fallback")
