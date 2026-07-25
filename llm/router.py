from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

from .types import Route, RouteDecision


def _contains_any(text: str, phrases: Iterable[str]) -> bool:
	t = text.lower()
	return any(p in t for p in phrases)


def _has_url(text: str) -> bool:
	return bool(re.search(r"https?://\S+", text))


@dataclass
class RouterConfig:
	# If set, `/route X` forces routing until cleared.
	forced_route: Optional[Route] = None


class HybridRouter:
	"""
	Rules-first router with an optional classifier hook.

	V1 uses deterministic heuristics; a lightweight classifier can be added later
	without changing the public interface.
	"""

	# High-signal web intent words.
	_WEB_PHRASES = (
		"search",
		"research",
		"google ",
		"browse ",
		"navigate ",
		"open website",
		"open url",
		"look up",
		"find sources",
		"latest",
		"current",
	)

	# High-signal medical intent words.
	_MEDICAL_PHRASES = (
		"symptom",
		"diagnos",
		"treatment",
		"medicine",
		"medication",
		"dosage",
		"dose",
		"side effect",
		"contraindication",
		"pregnan",
		"breastfeed",
		"blood pressure",
		"bp ",
		"heart rate",
		"pulse",
		"fever",
		"chest pain",
		"shortness of breath",
		"pain",
		"infection",
		"antibiotic",
		"insulin",
		"diabetes",
		"asthma",
		"cancer",
		"stroke",
		"emergency",
	)

	def __init__(self, config: Optional[RouterConfig] = None):
		self.config = config or RouterConfig()

	def set_forced_route(self, route: Optional[Route]) -> None:
		self.config.forced_route = route

	def decide(self, user_input: str) -> RouteDecision:
		ui = user_input.strip()
		if self.config.forced_route is not None:
			return RouteDecision(
				route=self.config.forced_route,
				reason=f"forced_route={self.config.forced_route.value}",
				confidence=1.0,
				override=True,
			)

		ui_lower = ui.lower()

		# Web route (explicit search/browse OR URL present).
		if _has_url(ui) or _contains_any(ui_lower, self._WEB_PHRASES):
			return RouteDecision(route=Route.WEB, reason="web_intent_detected", confidence=0.9)

		# Medical route.
		if _contains_any(ui_lower, self._MEDICAL_PHRASES):
			return RouteDecision(route=Route.MEDICAL, reason="medical_intent_detected", confidence=0.9)

		return RouteDecision(route=Route.GENERAL, reason="default_general", confidence=0.6)

