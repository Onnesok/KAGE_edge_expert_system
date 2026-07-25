from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional

from ..types import ProviderResponse
from .base import LLMProvider


class GeminiProvider(LLMProvider):
	def __init__(self, *, api_key: str, default_model: str):
		self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
		self.default_model = default_model
		self._configured = False

	def _ensure_configured(self) -> None:
		if self._configured:
			return
		if not self.api_key:
			raise RuntimeError("GEMINI_API_KEY is not set")

		import google.generativeai as genai  # type: ignore

		genai.configure(api_key=self.api_key)
		self._configured = True

	def generate(
		self,
		*,
		messages: List[Dict[str, Any]],
		model: Optional[str] = None,
		stream_to_stdout: bool = True,
		on_chunk: Optional[Callable[[str], None]] = None,
	) -> ProviderResponse:
		# Gemini provider is used for web synthesis (non-streaming in v1 for simplicity).
		# We convert chat messages to a single prompt to keep integration minimal.
		self._ensure_configured()

		import google.generativeai as genai  # type: ignore

		model_name = model or self.default_model

		# Basic flattening: concatenate role-tagged messages.
		parts: List[str] = []
		for msg in messages:
			role = msg.get("role", "user")
			content = msg.get("content", "")
			if content:
				parts.append(f"{role.upper()}: {content}")
		prompt = "\n\n".join(parts).strip()

		gm = genai.GenerativeModel(model_name)
		resp = gm.generate_content(prompt)
		text = (resp.text or "").strip()

		if text:
			if on_chunk:
				on_chunk(text)
			elif stream_to_stdout:
				print(text, end="", flush=True)

		return ProviderResponse(text=text, provider="gemini", model=model_name)

