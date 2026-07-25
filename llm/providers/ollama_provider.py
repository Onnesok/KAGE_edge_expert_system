from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from config import ModelConfig
from tools.ollama import call_ollama_model_streaming, call_ollama_model_streaming_with_voice

from ..types import ProviderResponse
from .base import LLMProvider


class OllamaProvider(LLMProvider):
	def __init__(self, *, model_config: ModelConfig, voice_mode: bool, voice_available: bool):
		self.model_config = model_config
		self.voice_mode = voice_mode
		self.voice_available = voice_available

	def generate(
		self,
		*,
		messages: List[Dict[str, Any]],
		model: Optional[str] = None,
		stream_to_stdout: bool = True,
		on_chunk: Optional[Callable[[str], None]] = None,
	) -> ProviderResponse:
		model_name = model or self.model_config.ollama_model

		response_text = ""
		if self.voice_mode and self.voice_available:
			stream = call_ollama_model_streaming_with_voice(messages, model_name, self.model_config)
		else:
			stream = call_ollama_model_streaming(messages, model_name, self.model_config)

		for chunk in stream:
			if chunk:
				if on_chunk:
					on_chunk(chunk)
				elif stream_to_stdout:
					print(chunk, end="", flush=True)
			response_text += chunk

		return ProviderResponse(text=response_text, provider="ollama", model=model_name)

