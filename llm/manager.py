from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from config import ModelConfig
from tools.real_browser import RealBrowserSearch

from .router import HybridRouter
from .types import Route
from .providers.gemini_provider import GeminiProvider
from .providers.ollama_provider import OllamaProvider


class LLMManager:
	"""
	Orchestrates routing + provider calls for each user turn.

	Design goals:
	- Keep provider choice centralized (general vs medical vs web).
	- Preserve the existing streaming UX (printing chunks as they arrive).
	"""

	def __init__(self, *, model_config: ModelConfig, voice_mode: bool, voice_available: bool):
		self.model_config = model_config
		self.router = HybridRouter()

		self.ollama = OllamaProvider(
			model_config=model_config,
			voice_mode=voice_mode,
			voice_available=voice_available,
		)
		self.gemini = GeminiProvider(
			api_key=model_config.gemini_api_key,
			default_model=model_config.gemini_text_model,
		)

	def set_forced_route(self, route: Optional[Route]) -> None:
		self.router.set_forced_route(route)

	def _build_ollama_messages(self, chat_agent: Any, user_input: str, *, medical: bool) -> List[Dict[str, Any]]:
		# Mochi sensor refresh behavior preserved from ChatAgent._process_with_ollama
		fresh_mochi_data = None
		try:
			if getattr(chat_agent, "_is_mochi_question")(user_input):
				print("[INFO] Detected Mochi sensor question - fetching fresh data from server...")
				from utils.mochi_client import fetch_mochi_data
				import time

				try:
					from utils.wifi_manager import get_wifi_manager

					manager = get_wifi_manager()
					current_network = manager.get_current_wifi_network()
					if current_network != manager.mochi_ssid:
						print("[INFO] Not on Mochi network, switching to Mochi network...")
						manager.connect_to_mochi_network()
						time.sleep(3)
				except Exception as e:
					print(f"[WARNING] WiFi switch warning: {e}")

				fresh_mochi_data = fetch_mochi_data()
				if fresh_mochi_data:
					print(
						f"[INFO] Fresh data received - Temp: {fresh_mochi_data.get('temperature', 'N/A')}°C, "
						f"Humidity: {fresh_mochi_data.get('humidity', 'N/A')}%"
					)
				else:
					print("[WARNING] Could not fetch fresh data - using cached data if available")
				time.sleep(1)
		except Exception:
			fresh_mochi_data = None

		force_refresh = False if fresh_mochi_data else getattr(chat_agent, "_is_mochi_question")(user_input)
		system_prompt = getattr(chat_agent, "_create_ollama_system_prompt")(force_refresh=force_refresh, fresh_data=fresh_mochi_data)

		messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]

		if medical:
			messages.append(
				{
					"role": "system",
					"content": (
						"MEDICAL MODE:\n"
						"- You are a medical-information assistant (not a doctor).\n"
						"- Do not provide a definitive diagnosis.\n"
						"- Prefer safe, general information; ask clarifying questions.\n"
						"- For emergencies (e.g., severe chest pain, trouble breathing, stroke signs), "
						"advise immediate emergency services.\n"
						"- Avoid dosage instructions unless the user provides a prescription context and you clearly state limits.\n"
						"- Be clear about uncertainty and recommend professional care.\n"
					),
				}
			)

		# Add explicit Mochi data message (preserve existing behavior)
		try:
			if fresh_mochi_data and getattr(chat_agent, "_is_mochi_question")(user_input):
				fresh_temp = fresh_mochi_data.get("temperature", "N/A")
				fresh_humidity = fresh_mochi_data.get("humidity", "N/A")
				fresh_co2 = fresh_mochi_data.get("co2", "N/A")
				fresh_pm25 = fresh_mochi_data.get("pm25", "N/A")
				messages.append(
					{
						"role": "system",
						"content": (
							"[CRITICAL] User is asking about sensor data. The FRESH data just fetched from Mochi server is: "
							f"Temperature={fresh_temp}°C, Humidity={fresh_humidity}%, CO2={fresh_co2}ppm, PM2.5={fresh_pm25}μg/m³. "
							"You MUST use these EXACT values in your response. DO NOT use any other values."
						),
					}
				)
		except Exception:
			pass

		# Load conversation history (persistent memory preferred)
		if getattr(chat_agent, "memory", None):
			conversation_history = chat_agent.memory.get_context_for_current_message(user_input, limit=50)
			for msg in conversation_history:
				messages.append({"role": msg["role"], "content": msg["content"]})

			# Personal info questions: inject key info summary
			try:
				if getattr(chat_agent, "_is_personal_info_question")(user_input):
					comprehensive_context = chat_agent.memory.get_conversation_history(limit=100)
					context_summary = getattr(chat_agent, "_extract_key_information")(comprehensive_context)
					if context_summary:
						messages.append({"role": "system", "content": f"IMPORTANT CONTEXT: {context_summary}"})
					else:
						fallback_context = getattr(chat_agent, "_get_fallback_context")(user_input)
						if fallback_context:
							messages.append({"role": "system", "content": f"IMPORTANT CONTEXT: {fallback_context}"})
			except Exception:
				pass
		elif getattr(chat_agent, "conversation_history", None):
			messages.extend(chat_agent.conversation_history[-10:])

		# Personal / memory questions — inject stored context
		try:
			if getattr(chat_agent, "_is_personal_info_question", None) and chat_agent._is_personal_info_question(user_input):
				if getattr(chat_agent, "memory", None):
					comprehensive_context = chat_agent.memory.get_conversation_history(limit=100)
					context_summary = getattr(chat_agent, "_extract_key_information")(comprehensive_context)
					if context_summary:
						messages.append({"role": "system", "content": f"IMPORTANT CONTEXT FROM MEMORY: {context_summary}"})
					else:
						fallback_context = getattr(chat_agent, "_get_fallback_context", lambda _: None)(user_input)
						if fallback_context:
							messages.append({"role": "system", "content": f"IMPORTANT CONTEXT FROM MEMORY: {fallback_context}"})
				messages.append(
					{
						"role": "system",
						"content": (
							"The user is asking about themselves or this conversation. "
							"Answer directly using ONLY facts from the conversation history and memory above. "
							"Do not invent names or guess. If unknown, say you do not have that information yet."
						),
					}
				)
		except Exception:
			pass

		messages.append({"role": "user", "content": user_input})
		return messages

	def _handle_web_turn(self, chat_agent: Any, user_input: str, on_chunk=None) -> str:
		# Collect sources using your existing real browser multi-link collector.
		# IMPORTANT: disable the internal Ollama summarizer so Gemini is clearly the final answerer.
		browser = RealBrowserSearch()
		collected = browser.search_with_multiple_links(user_input, max_links=3, summarize=False)

		system = (
			"You are a web research assistant. Use the provided extracted page content to answer.\n"
			"- Prefer factual, concise answers.\n"
			"- If the content is insufficient, say what is missing.\n"
			"- Include a short 'Sources' list using any URLs present in the content.\n"
		)

		messages = [
			{"role": "system", "content": system},
			{"role": "user", "content": f"User question/query:\n{user_input}\n\nCollected web content:\n{collected}"},
		]

		resp = self.gemini.generate(
			messages=messages,
			model=self.model_config.gemini_web_model,
			stream_to_stdout=on_chunk is None,
			on_chunk=on_chunk,
		)
		return resp.text

	def handle_turn(self, chat_agent: Any, user_input: str, on_chunk=None) -> str:
		# Keep provider voice state in sync with ChatAgent.
		try:
			self.ollama.voice_mode = bool(getattr(chat_agent, "voice_mode", False))
			self.ollama.voice_available = bool(getattr(chat_agent, "voice_available", False))
		except Exception:
			pass

		decision = self.router.decide(user_input)
		try:
			chat_agent.last_route = decision.route.value
		except Exception:
			pass
		try:
			print(f"[ROUTE] route={decision.route.value} reason={decision.reason} confidence={decision.confidence:.2f}")
		except Exception:
			pass

		if decision.route == Route.WEB:
			try:
				print(f"[LLM] provider=gemini model={self.model_config.gemini_web_model}")
			except Exception:
				pass
			return self._handle_web_turn(chat_agent, user_input, on_chunk=on_chunk)

		medical = decision.route == Route.MEDICAL
		messages = self._build_ollama_messages(chat_agent, user_input, medical=medical)
		model_name = self.model_config.ollama_medical_model if medical else self.model_config.ollama_model
		try:
			print(f"[LLM] provider=ollama model={model_name}")
		except Exception:
			pass

		resp = self.ollama.generate(
			messages=messages,
			model=model_name,
			stream_to_stdout=on_chunk is None,
			on_chunk=on_chunk,
		)
		if medical and "model '" in resp.text and "not found" in resp.text:
			return (
				resp.text.strip()
				+ "\n\nFix: install the medical model with `ollama pull medllama2:7b` "
				+ "or set `OLLAMA_MEDICAL_MODEL` to a model you have in `ollama list`."
			)
		cleaned = getattr(chat_agent, "_clean_ollama_response")(resp.text)

		# Process tool calls / pattern matches using existing agent logic.
		function_result = getattr(chat_agent, "_process_ollama_function_calls")(cleaned, user_input)
		if function_result and "[TOOL:" in function_result:
			execute_tool_str = getattr(chat_agent, "_execute_tool_from_string", None)
			if execute_tool_str:
				function_result = execute_tool_str(function_result)
		if function_result:
			if not hasattr(chat_agent, "conversation_history"):
				chat_agent.conversation_history = []
			chat_agent.conversation_history.append({"role": "user", "content": user_input})
			chat_agent.conversation_history.append({"role": "assistant", "content": function_result})
			return function_result

		if not hasattr(chat_agent, "conversation_history"):
			chat_agent.conversation_history = []
		chat_agent.conversation_history.append({"role": "user", "content": user_input})
		chat_agent.conversation_history.append({"role": "assistant", "content": cleaned})
		return cleaned

