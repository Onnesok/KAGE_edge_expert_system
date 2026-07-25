from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Route(str, Enum):
	GENERAL = "general"
	WEB = "web"
	MEDICAL = "medical"


@dataclass(frozen=True)
class RouteDecision:
	route: Route
	reason: str
	confidence: float  # 0.0-1.0
	override: bool = False


@dataclass(frozen=True)
class ProviderResponse:
	text: str
	provider: str
	model: Optional[str] = None

