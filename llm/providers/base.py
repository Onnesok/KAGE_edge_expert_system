from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional

from ..types import ProviderResponse


class LLMProvider(ABC):
	@abstractmethod
	def generate(
		self,
		*,
		messages: List[Dict[str, Any]],
		model: Optional[str] = None,
		stream_to_stdout: bool = True,
		on_chunk: Optional[Callable[[str], None]] = None,
	) -> ProviderResponse:
		"""Generate a response from provider."""

