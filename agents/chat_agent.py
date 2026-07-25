from typing import Any, Dict, List, Optional
from datetime import datetime

from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_exponential

# Import LangGraph workflows with fallback
try:
    from .conversation_workflow import run_conversation_workflow
    from .camera_workflow import run_camera_workflow
    from .search_workflow import run_enhanced_search_workflow
    from .realtime_camera_workflow import run_realtime_camera_workflow
    LANGGRAPH_AVAILABLE = True
except ImportError as e:
    print(f"LangGraph not available: {e}")
    print("Install with: pip install langgraph langchain")
    LANGGRAPH_AVAILABLE = False
    
    # Create dummy functions for fallback
    def run_conversation_workflow(*args, **kwargs):
        return "LangGraph not available. Please install: pip install langgraph langchain"
    
    def run_camera_workflow(*args, **kwargs):
        return "LangGraph not available. Please install: pip install langgraph langchain"
    
    def run_enhanced_search_workflow(*args, **kwargs):
        return "LangGraph not available. Please install: pip install langgraph langchain"
    
    def run_realtime_camera_workflow(*args, **kwargs):
        return "LangGraph not available. Please install: pip install langgraph langchain"

from tools.search import search_list_links
from tools.browser import (
	playwright_navigate,
	playwright_snapshot,
	playwright_click,
	playwright_type,
)
from tools.net import http_get
from tools.fs import read_text_file as read_file, write_text_file as write_file
from tools.images import take_screenshot, analyze_screenshot, download_and_analyze_image
from tools.camera import capture_camera_image, start_camera_stream
from tools.voice import speak_text, listen_for_speech, speak_text_async
from tools.yolo import detect_objects_yolo

# The following symbols are expected to be imported from main at runtime via use-sites:
# - model_config, SYSTEM_PROMPT, OLLAMA_AVAILABLE, YOLO_AVAILABLE
# - analyze_image, take_camera_photo, take_and_analyze_photo, analyze_realtime_camera,
#   monitor_camera_continuously, start_yolo_camera_stream, monitor_camera_with_yolo,
#   detect_and_analyze_objects, calculator, check_ollama_models, pull_ollama_model,
#   open_browser
# To avoid circular imports, we will import them lazily inside methods where needed.


class ChatAgent:
	def __init__(self):
		from main import model_config, VOICE_AVAILABLE  # lazy to avoid circulars
		
		# Initialize persistent memory system
		try:
			from utils.persistent_memory import get_memory
			self.memory = get_memory()
			print("[OK] Persistent memory system initialized")
		except Exception as e:
			print(f"[WARNING] Persistent memory not available: {e}")
			self.memory = None
		
		# Legacy conversation history (for backward compatibility)
		self.conversation_history: List[Dict[str, Any]] = []
		
		# Load user preferences from persistent memory
		if self.memory:
			preferences = self.memory.get_user_preferences()
			self.voice_mode = preferences.get('voice_mode', False)
			print(f"📝 Loaded user preferences: voice_mode={self.voice_mode}")
			
			# Auto-switch to the thread with the most messages (main conversation)
			self._auto_switch_to_main_thread()
		else:
			self.voice_mode = False
		
		self.voice_available = VOICE_AVAILABLE
		self.model_config = model_config
		self.llm_manager = None
		
		# Initialize enhanced voice system
		try:
			from tools.voice import set_default_voice_provider
			set_default_voice_provider("edge")  # Set to Edge TTS for better quality
		except Exception as e:
			print(f"Voice system initialization: {e}")
		try:
			load_dotenv()
		except Exception:
			pass
		# Test Ollama connectivity if available
		from main import OLLAMA_AVAILABLE
		if OLLAMA_AVAILABLE:
			try:
				import ollama
				ollama.list()
				print("Ollama connection successful.")
			except Exception as e:
				print(f"Warning: Ollama connection failed: {e}")
				print("Make sure Ollama is running: ollama serve")

		# Initialize LLM manager (routes general/web/medical)
		try:
			from llm.manager import LLMManager

			self.llm_manager = LLMManager(
				model_config=self.model_config,
				voice_mode=self.voice_mode,
				voice_available=self.voice_available,
			)
		except Exception as e:
			print(f"[WARNING] LLMManager initialization failed: {e}")

	# Removed Gemini call_model method - using Ollama only

	def process_user_input(self, user_input: str, on_chunk=None) -> str:
		try:
			from main import OLLAMA_AVAILABLE

			# Check for batch detection override
			ui_lower = user_input.lower()
			batch_detection_phrases = [
				'detect videos', 'test videos', 'batch detect', 'test all videos',
				'run detection on videos', 'detect from videos', 'test dataset',
				'check videos', 'test training videos'
			]
			if any(phrase in ui_lower for phrase in batch_detection_phrases):
				from tools.batch_anomaly_detection import batch_detect_videos
				print(" Running batch detection on all training videos...")
				batch_detect_videos(threshold_scale=5.0)
				return " Batch detection completed. Check console for detailed results."

			if self.llm_manager is None:
				# Fallback to legacy Ollama processing
				response = self._process_with_ollama(user_input, on_chunk=on_chunk)
			else:
				response = self.llm_manager.handle_turn(self, user_input, on_chunk=on_chunk)
			
			# Save both user message and assistant response to persistent memory after processing
			if self.memory:
				try:
					from config import STORE_MEDICAL_IN_MEMORY
					if (not STORE_MEDICAL_IN_MEMORY) and getattr(self, "last_route", "") == "medical":
						# Optional privacy guardrail: do not persist medical content.
						pass
					else:
						self.memory.add_message("user", user_input)
						self.memory.add_message("assistant", response)
				except Exception:
					# Fail open to preserve existing behavior.
					self.memory.add_message("user", user_input)
					self.memory.add_message("assistant", response)
			
			return response
		except Exception as e:
			return f"Error: {e}"

	def set_route_override(self, route: str | None) -> str:
		"""Force routing to a specific route (general/web/medical) until cleared."""
		if not self.llm_manager:
			return "LLMManager not available; cannot set route override."
		from llm.types import Route

		if route is None:
			self.llm_manager.set_forced_route(None)
			return "Route override cleared."

		route_lower = route.strip().lower()
		if route_lower in ("general", "chat", "default"):
			self.llm_manager.set_forced_route(Route.GENERAL)
			return "Route override set: general."
		if route_lower in ("web", "browse", "search"):
			self.llm_manager.set_forced_route(Route.WEB)
			return "Route override set: web."
		if route_lower in ("medical", "med", "health"):
			self.llm_manager.set_forced_route(Route.MEDICAL)
			return "Route override set: medical."

		return "Unknown route. Use: general | web | medical | clear"

	def _process_with_langgraph(self, user_input: str) -> str:
		"""Process user input using LangGraph conversation workflow."""
		from main import OLLAMA_AVAILABLE
		if not OLLAMA_AVAILABLE:
			return "Ollama not available. Install with: pip install ollama"
		
		try:
			# Use LangGraph conversation workflow
			conversation_history = []
			if hasattr(self, 'conversation_history') and self.conversation_history:
				conversation_history = self.conversation_history[-5:]  # Last 5 messages
			
			response = run_conversation_workflow(user_input, conversation_history)
			
			# Update conversation history
			if not hasattr(self, 'conversation_history'):
				self.conversation_history = []
			self.conversation_history.append({"role": "user", "content": user_input})
			self.conversation_history.append({"role": "assistant", "content": response})
			
			return response
		except Exception as e:
			print(f"LangGraph workflow failed, falling back to legacy Ollama: {e}")
			# Fallback to legacy Ollama processing
			return self._process_with_ollama(user_input)

	def _process_with_ollama(self, user_input: str, on_chunk=None) -> str:
		"""Legacy Ollama processing (kept for fallback)."""
		from main import OLLAMA_AVAILABLE
		if not OLLAMA_AVAILABLE:
			return "Ollama not available. Install with: pip install ollama"
		try:
			ui_lower = user_input.strip().lower()
			
			# Check for direct tool requests first
			if 'realtime vision' in ui_lower or 'real time vision' in ui_lower or 'continuous vision' in ui_lower or 'live vision' in ui_lower or 'speak what you see' in ui_lower or 'read aloud' in ui_lower:
				from main import start_llava_realtime_vision
				print(" Starting real-time vision analysis...")
				result = start_llava_realtime_vision()
				return f" Real-time vision analysis started with speech!\n{result}"
			elif 'camera stream with llm' in ui_lower or 'interactive camera' in ui_lower or 'camera stream llm' in ui_lower:
				from main import start_interactive_camera_stream_with_llm
				print(" Starting Interactive Camera Stream with LLM...")
				result = start_interactive_camera_stream_with_llm()
				return f" Interactive Camera Stream with LLM started!\n{result}"
			elif 'camera stream' in ui_lower or 'start camera' in ui_lower:
				from main import start_llava_realtime_vision
				print(" Starting LLaVA real-time vision analysis...")
				result = start_llava_realtime_vision()
				return f" LLaVA real-time vision analysis started!\n{result}"
			# Photo commands are handled in the main pattern matching section
			# No need to duplicate them here
			elif 'research' in ui_lower:
				# Research commands use efficient search
				q = user_input.replace('research', '').strip()
				if not q:
					q = user_input.strip()
				print(f"🔬 Using efficient research for: {q}")
				from tools.search import web_search
				search_result = web_search(q)
				return search_result
			elif ('search with browser' in ui_lower or 'browser search' in ui_lower or 
				  'search with real browser' in ui_lower or 'real browser search' in ui_lower or
				  'search with reak browser' in ui_lower or 'reak browser search' in ui_lower or
				  'browser' in ui_lower and 'search' in ui_lower):
				# Explicit browser search commands
				q = user_input
				# Try specific patterns first
				if 'search with browser' in ui_lower:
					q = q.replace('search with browser', '').strip()
				elif 'search with real browser' in ui_lower:
					q = q.replace('search with real browser', '').strip()
				elif 'search with reak browser' in ui_lower:
					q = q.replace('search with reak browser', '').strip()
				elif 'browser search' in ui_lower:
					q = q.replace('browser search', '').strip()
				elif 'real browser search' in ui_lower:
					q = q.replace('real browser search', '').strip()
				elif 'reak browser search' in ui_lower:
					q = q.replace('reak browser search', '').strip()
				else:
					# Fallback: remove "search" and "browser" words
					q = q.replace('search', '').replace('browser', '').strip()
				
				if not q:
					q = user_input.strip()
				print(f" Using real browser search for: {q}")
				from tools.real_browser import RealBrowserSearch
				browser = RealBrowserSearch()
				search_result = browser.search_with_multiple_links(q)
				return search_result
			elif 'search' in ui_lower:
				# Regular search commands use real browser search by default
				q = user_input.replace('search', '').strip()
				if not q:
					q = user_input.strip()
				print(f" Using real browser search for: {q}")
				from tools.real_browser import RealBrowserSearch
				browser = RealBrowserSearch()
				search_result = browser.search_with_multiple_links(q)
				return search_result
			elif ui_lower.startswith("search ") or ui_lower.startswith("search about "):
				# Search about commands use real browser search
				q = user_input.strip()
				if q.lower().startswith("search about "):
					q = q[len("search about "):].strip()
				elif q.lower().startswith("search "):
					q = q[len("search "):].strip()
				if not q:
					q = user_input.strip()
				print(f" Using real browser search for: {q}")
				from tools.real_browser import RealBrowserSearch
				browser = RealBrowserSearch()
				search_result = browser.search_with_multiple_links(q)
				return search_result
			
			# Check if this is a Mochi sensor question and refresh data if needed
			fresh_mochi_data = None
			if self._is_mochi_question(user_input):
				print("[INFO] Detected Mochi sensor question - fetching fresh data from server...")
				from utils.mochi_client import fetch_mochi_data, get_mochi_client
				import time
				# Ensure we're on Mochi network
				try:
					from utils.wifi_manager import get_wifi_manager
					manager = get_wifi_manager()
					current_network = manager.get_current_wifi_network()
					if current_network != manager.mochi_ssid:
						print("[INFO] Not on Mochi network, switching to Mochi network...")
						manager.connect_to_mochi_network()
						time.sleep(3)  # Wait for network to stabilize
				except Exception as e:
					print(f"[WARNING] WiFi switch warning: {e}")
				
				# Fetch fresh data
				fresh_mochi_data = fetch_mochi_data()
				if fresh_mochi_data:
					print(f"[INFO] Fresh data received - Temp: {fresh_mochi_data.get('temperature', 'N/A')}°C, Humidity: {fresh_mochi_data.get('humidity', 'N/A')}%")
				else:
					print("[WARNING] Could not fetch fresh data - using cached data if available")
				time.sleep(1)  # Wait for fetch to complete
			
			# Use streaming Ollama for immediate response
			# Don't force refresh again if we already fetched fresh data above
			force_refresh = False if fresh_mochi_data else self._is_mochi_question(user_input)
			messages = [{"role": "system", "content": self._create_ollama_system_prompt(force_refresh=force_refresh, fresh_data=fresh_mochi_data)}]
			
			# For Mochi questions, add explicit fresh data message
			if fresh_mochi_data and self._is_mochi_question(user_input):
				fresh_temp = fresh_mochi_data.get('temperature', 'N/A')
				fresh_humidity = fresh_mochi_data.get('humidity', 'N/A')
				fresh_co2 = fresh_mochi_data.get('co2', 'N/A')
				fresh_pm25 = fresh_mochi_data.get('pm25', 'N/A')
				messages.append({
					"role": "system",
					"content": f"[CRITICAL] User is asking about sensor data. The FRESH data just fetched from Mochi server is: Temperature={fresh_temp}°C, Humidity={fresh_humidity}%, CO2={fresh_co2}ppm, PM2.5={fresh_pm25}μg/m³. You MUST use these EXACT values in your response. DO NOT use any other values."
				})
			
			# Get conversation history from persistent memory (excluding current user message)
			if self.memory:
				conversation_history = self.memory.get_context_for_current_message(user_input, limit=50)
				# Convert to the format expected by Ollama
				# Note: conversation_history is already in chronological order (oldest first)
				for msg in conversation_history:
					messages.append({"role": msg["role"], "content": msg["content"]})
				
			# Personal / session meta questions: inject key info summary
				if self._is_personal_info_question(user_input):
					# Get comprehensive context for personal questions
					comprehensive_context = self.memory.get_conversation_history(limit=100)
					context_summary = self._extract_key_information(comprehensive_context)
					if context_summary:
						messages.append({"role": "system", "content": f"IMPORTANT CONTEXT: {context_summary}"})
					else:
						# Fallback: search for specific information in the database
						fallback_context = self._get_fallback_context(user_input)
						if fallback_context:
							messages.append({"role": "system", "content": f"IMPORTANT CONTEXT: {fallback_context}"})
				
				# Context loaded from persistent memory
			elif hasattr(self, 'conversation_history') and self.conversation_history:
				# Fallback to legacy conversation history
				messages.extend(self.conversation_history[-10:])
			
			messages.append({"role": "user", "content": user_input})
			
			# Choose streaming method based on voice mode
			if self.voice_mode and self.voice_available:
				# Use streaming with immediate voice
				from tools.ollama import call_ollama_model_streaming_with_voice
				response = ""
				for chunk in call_ollama_model_streaming_with_voice(messages, self.model_config.ollama_model, self.model_config):
					if chunk:
						if on_chunk:
							on_chunk(chunk)
						else:
							print(chunk, end="", flush=True)
					response += chunk
			else:
				# Use regular streaming without voice
				from tools.ollama import call_ollama_model_streaming
				response = ""
				for chunk in call_ollama_model_streaming(messages, self.model_config.ollama_model, self.model_config):
					if chunk:
						if on_chunk:
							on_chunk(chunk)
						else:
							print(chunk, end="", flush=True)
					response += chunk
			
			# Clean up response
			response = self._clean_ollama_response(response)
			
			# Process function calls
			function_result = self._process_ollama_function_calls(response, user_input)
			if function_result and "[TOOL:" in function_result:
				function_result = self._execute_tool_from_string(function_result)
			if function_result:
				# Update conversation history
				if not hasattr(self, 'conversation_history'):
					self.conversation_history = []
				self.conversation_history.append({"role": "user", "content": user_input})
				self.conversation_history.append({"role": "assistant", "content": function_result})
				return function_result
			
			# Update conversation history
			if not hasattr(self, 'conversation_history'):
				self.conversation_history = []
			self.conversation_history.append({"role": "user", "content": user_input})
			self.conversation_history.append({"role": "assistant", "content": response})
			return response
		except Exception as e:
			return f"Error with Ollama: {e}"

	def _clean_ollama_response(self, response: str) -> str:
		"""Clean up Ollama response by removing thinking tags and extra formatting."""
		import re
		
		if not response:
			return response
		
		# Remove any remaining thinking-related text and tags
		response = re.sub(r'<think>.*?</think>', '', response, flags=re.DOTALL)
		response = re.sub(r'<thinking>.*?</thinking>', '', response, flags=re.DOTALL)
		response = re.sub(r'<reasoning>.*?</reasoning>', '', response, flags=re.DOTALL)
		response = re.sub(r'<analysis>.*?</analysis>', '', response, flags=re.DOTALL)
		response = re.sub(r'<step>.*?</step>', '', response, flags=re.DOTALL)
		
		# Remove common thinking phrases
		thinking_phrases = [
			r'Let me think.*?\.',
			r'I need to consider.*?\.',
			r'Let me analyze.*?\.',
			r'First, let me.*?\.',
			r'To answer this.*?\.',
			r'Let me break this down.*?\.',
			r'I should.*?\.',
			r'Let me process.*?\.'
		]
		
		for phrase in thinking_phrases:
			response = re.sub(phrase, '', response, flags=re.DOTALL | re.IGNORECASE)
		
		# Clean up extra whitespace and newlines
		response = response.strip()
		
		# Remove any leading/trailing empty lines
		lines = response.split('\n')
		cleaned_lines = []
		for line in lines:
			line = line.strip()
			if line:  # Only keep non-empty lines
				cleaned_lines.append(line)
		
		return '\n'.join(cleaned_lines)

	def _test_camera(self) -> str:
		"""Test camera functionality with a simple window."""
		try:
			import cv2
			import time
			
			cap = cv2.VideoCapture(0)
			if not cap.isOpened():
				return "Error: Cannot access camera. Make sure your webcam is connected."
			
			print("Testing camera - window should appear. Press 'q' to close.")
			
			start_time = time.time()
			while time.time() - start_time < 5:  # Test for 5 seconds
				ret, frame = cap.read()
				if not ret:
					break
				
				cv2.imshow('Camera Test', frame)
				
				if cv2.waitKey(1) & 0xFF == ord('q'):
					break
			
			cap.release()
			cv2.destroyAllWindows()
			return "Camera test completed. Did you see the window?"
			
		except Exception as e:
			return f"Camera test error: {e}"

	def _simple_camera_test(self) -> str:
		"""Simple camera test with YOLO detection."""
		try:
			import cv2
			import time
			from ultralytics import YOLO
			
			# Load YOLO model
			model = YOLO('yolov8n.pt')
			
			cap = cv2.VideoCapture(0)
			if not cap.isOpened():
				return "Error: Cannot access camera."
			
			print("Simple camera test - window should appear. Press 'q' to close.")
			
			start_time = time.time()
			frame_count = 0
			
			while time.time() - start_time < 10:  # Test for 10 seconds
				ret, frame = cap.read()
				if not ret:
					break
				
				frame_count += 1
				
				# Run YOLO detection
				results = model(frame, conf=0.5, verbose=False)
				
				# Draw bounding boxes
				for result in results:
					boxes = result.boxes
					if boxes is not None:
						for box in boxes:
							class_id = int(box.cls[0])
							class_name = model.names[class_id]
							confidence = float(box.conf[0])
							
							x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
							cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
							label = f"{class_name}: {confidence:.2f}"
							cv2.putText(frame, label, (x1, y1 - 10), 
									   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
				
				# Add frame info
				cv2.putText(frame, f"Frame: {frame_count}", (10, 30), 
						   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
				
				cv2.imshow('Simple Camera Test', frame)
				
				if cv2.waitKey(1) & 0xFF == ord('q'):
					break
			
			cap.release()
			cv2.destroyAllWindows()
			return f"Simple camera test completed. Processed {frame_count} frames."
			
		except Exception as e:
			return f"Simple camera test error: {e}"

	def _start_llava_realtime_vision(self, duration: int = 0, analysis_interval: float = 3.0) -> str:
		"""Start LLaVA-only realtime vision analysis."""
		from main import start_llava_realtime_vision
		return start_llava_realtime_vision(duration, analysis_interval)

	def _is_mochi_question(self, user_input: str) -> bool:
		"""Check if the user is asking about Mochi sensor data."""
		ui_lower = user_input.lower()
		mochi_keywords = [
			'temperature', 'temp', 'humidity', 'air quality', 'co2', 'tvoc',
			'pm2.5', 'pm10', 'sensor', 'mochi', 'environmental', 'environment',
			'what\'s the', 'what is the', 'check the', 'show me', 'tell me about',
			'current', 'reading', 'sensor data', 'sensor reading'
		]
		return any(keyword in ui_lower for keyword in mochi_keywords)
	
	def _get_mochi_context(self, force_refresh: bool = False, fresh_data: Dict[str, Any] = None) -> str:
		"""Get Mochi sensor data context for agent awareness."""
		try:
			from utils.mochi_client import get_mochi_client, fetch_mochi_data
			import time
			
			# Use fresh data if provided, otherwise fetch or use cached
			if fresh_data is not None:
				# Use the fresh data directly
				sensors = {
					"temperature": fresh_data.get('temperature'),
					"humidity": fresh_data.get('humidity'),
					"pm25": fresh_data.get('pm25'),
					"pm10": fresh_data.get('pm10'),
					"co2": fresh_data.get('co2'),
					"tvoc": fresh_data.get('tvoc'),
					"air_quality": fresh_data.get('airQuality'),
				}
				last_update = fresh_data.get('_fetched_datetime', datetime.now().isoformat())
				is_stale = False
			else:
				# Force refresh if requested or if no data exists
				if force_refresh:
					print("[INFO] Refreshing Mochi sensor data...")
					fetch_mochi_data()
					time.sleep(1)
				
				client = get_mochi_client()
				mochi_data = client.get_data_for_agent()
				
				if not mochi_data.get("available", False):
					return ""
				
				sensors = mochi_data.get("sensors", {})
				if not sensors:
					return ""
				
				last_update = mochi_data.get('last_update', 'Unknown')
				
				# Check if data is stale (older than 30 seconds)
				is_stale = False
				if hasattr(client, 'last_update') and client.last_update:
					time_since_update = time.time() - client.last_update
					if time_since_update > 30:
						is_stale = True
			
			# Format the context with explicit emphasis on exact values
			context = f"""
=== MOCHI HARDWARE STATUS - CURRENT SENSOR READINGS ===
YOU MUST USE THESE EXACT VALUES WHEN ANSWERING:

Temperature: {sensors.get('temperature', 'N/A')}°C
Humidity: {sensors.get('humidity', 'N/A')}%
PM2.5: {sensors.get('pm25', 'N/A')} μg/m³
PM10: {sensors.get('pm10', 'N/A')} μg/m³
CO2: {sensors.get('co2', 'N/A')} ppm
TVOC: {sensors.get('tvoc', 'N/A')} ppb
Air Quality: {sensors.get('air_quality', 'N/A')}%
Last Update: {last_update}

CRITICAL RULES FOR SENSOR DATA:
1. When asked about temperature, you MUST say "{sensors.get('temperature', 'N/A')}°C" - NOT any other value
2. When asked about humidity, you MUST say "{sensors.get('humidity', 'N/A')}%" - NOT any other value
3. DO NOT convert temperatures unless asked (just use the exact value)
4. DO NOT make up values or use values from memory
5. If a value is "N/A", say "not available" - do not guess

Example: If asked "what is the temperature?", respond with "The temperature is {sensors.get('temperature', 'N/A')}°C" using the EXACT value above.
"""
			return context
		except Exception as e:
			print(f"[WARNING] Error getting Mochi context: {e}")
			return ""
	
	def _create_ollama_system_prompt(self, force_refresh: bool = False, fresh_data: Dict[str, Any] = None) -> str:
		mochi_context = self._get_mochi_context(force_refresh=force_refresh, fresh_data=fresh_data)
		base_prompt = """You are KAGE (Knowledge-Guided Agentic Governance Engine), a caregiver-facing AI assistant powered by Ollama.
You are NOT the human user. Never introduce yourself using the user's name.

RESPONSE GUIDELINES:
- Be conversational, clear, and respectful — suitable for elderly care contexts
- For greetings — respond warmly as KAGE
- If asked "who are you" — say you are KAGE, an AI assistant for caregivers
- If you see IMPORTANT CONTEXT, use it to answer questions about THE USER (not about yourself)
- Be helpful and engaging in all interactions

CRITICAL RULES - NO THINKING MODE:
- NEVER use <think> tags or show your thinking process
- NEVER explain your reasoning or internal thoughts
- NEVER show step-by-step analysis or reasoning
- NEVER use phrases like "Let me think", "I need to consider", "Let me analyze"
- ALWAYS respond directly and conversationally
- Do NOT mention tools unless specifically asked
- Just answer the user's question or request directly
- If you need to process information, do it silently and give the final answer
- DO NOT use tools for questions about files - only use tools when explicitly asked to perform file operations
- EXCEPTION: For file operations (create, write, read files), you MUST use the tool format below

MEMORY AND CONTEXT:
- ALWAYS use the conversation history provided to answer questions
- If the user asks about information they've shared before, use that information from the conversation
- Be consistent with information shared in previous messages
- Remember names, organizations, and details mentioned in the conversation
- If you see "IMPORTANT CONTEXT:" in the conversation, use that information to answer questions
- NEVER contradict information that has been clearly established in the conversation

CRITICAL CONTEXT USAGE:
- When you see "IMPORTANT CONTEXT:" you MUST use that information to answer the question
- For "whats my name" → respond with "Your name is [NAME]" using the context
- For "whats my organization name" → respond with "Your organization name is [ORGANIZATION]" using the context
- For "whats my friends name" → respond with "Your friend's name is [FRIEND_NAME]" using the context
- For "who am i" → provide a summary using the context information
- NEVER ignore IMPORTANT CONTEXT - it contains the correct answers
- For all other interactions, respond naturally and conversationally

WHEN TO USE TOOLS:
- Camera requests: "start camera stream" (uses YOLO + real-time Ollama analysis with voice announcements), "start llava vision" (LLaVA-only realtime analysis), "take photo", "monitor camera"
- File operations: ONLY when user explicitly requests file operations like "create file", "write file", "read file", "save file" - NOT when just mentioning files in questions
- Web requests: "search for", "browse to", "navigate to"
- Calculations: "calculate", "compute", "what is X + Y"
- Voice: "speak", "listen", "voice mode"

TOOL FORMAT (use when needed):
[TOOL: function_name] [PARAMS: {"param": "value"}]

CRITICAL: For file operations like "create file", "write file", "read file", you MUST use the tool format above. Do not just say "file created successfully" - actually execute the tool call. The system will handle the execution and return the result.

Available tools:
- start_yolo_camera_stream: Start YOLO-powered camera stream with Ollama object analysis
- start_camera_stream: Start LLaVA real-time vision analysis
- start_llava_realtime_vision: Start LLaVA-only realtime vision analysis (no YOLO required)
- take_camera_photo: Take a photo
- web_search: Search the web
- read_file: Read a file (use [TOOL: read_file] [PARAMS: {"path": "filename"}])
- write_file: Write a file (use [TOOL: write_file] [PARAMS: {"path": "filename", "content": "content"}])
- calculator: Do math
- speak_text: Convert text to speech

IMPORTANT: For file operations, use these EXACT formats:
- To create/write a file: [TOOL: write_file] [PARAMS: {"path": "filename", "content": "content"}]
- To read a file: [TOOL: read_file] [PARAMS: {"path": "filename"}]

Since you are using Ollama, ALL analysis (image analysis, object detection, camera analysis) will be processed by Ollama for consistent, local processing.

RESPONSE FORMAT: Give ONLY your direct response. No thinking, no explanations, no <think> tags.
""" + mochi_context
		return base_prompt

	def _process_ollama_function_calls(self, response: str, user_input: str) -> str:
		import re, json
		results = []
		executed_any = False
		
		# Check if this is a simple greeting or conversational input that shouldn't trigger tools
		user_input_lower = user_input.strip().lower()
		simple_greetings = ['hello', 'hi', 'hey', 'good morning', 'good afternoon', 'good evening', 'how are you', 'what\'s up', 'how do you do']
		
		# Enhanced natural language command detection (inspired by fast Llama3 chat)
		camera_phrases = [
			'run camera', 'start camera', 'turn on camera', 'open camera',
			'launch camera', 'begin camera', 'activate camera', 'enable camera',
			'show camera', 'display camera', 'camera on', 'start vision',
			'run vision', 'turn on vision', 'open vision', 'launch vision',
			'camera preview', 'show me the camera', 'let me see', 'show me what you see'
		]
		
		realtime_vision_phrases = [
			'realtime vision', 'real time vision', 'continuous vision', 'live vision',
			'streaming vision', 'constant vision', 'always watching', 'continuous analysis',
			'live analysis', 'realtime analysis', 'real time analysis', 'start watching',
			'begin watching', 'keep watching', 'watch continuously', 'analyze continuously',
			'read aloud', 'speak what you see', 'tell me what you see', 'describe continuously'
		]

		anomaly_detection_phrases = [
			'start detection', 'start anomaly detection', 'anomaly detection',
			'start realtime detection', 'start real time detection', 'start anomaly'
		]

		stop_detection_phrases = [
			'stop detection', 'stop anomaly detection', 'stop anomaly',
			'quit detection', 'end detection', 'stop realtime detection'
		]
		
		batch_detection_phrases = [
			'detect videos', 'test videos', 'batch detect', 'test all videos',
			'run detection on videos', 'detect from videos', 'test dataset',
			'check videos', 'test training videos'
		]
		
		capture_phrases = [
			'capture', 'snap photo', 'snap picture',
			'shoot photo', 'shoot picture', 'grab image', 'get image'
		]
		
		# Combined photo + analysis phrases (higher priority)
		photo_analysis_phrases = [
			'take a picture and say what', 'take a photo and say what', 'take picture and analyze',
			'take photo and analyze', 'take a picture and tell me', 'take a photo and tell me',
			'take picture and describe', 'take photo and describe', 'capture and analyze',
			'snap photo and analyze', 'shoot picture and analyze', 'take image and analyze',
			'take a picture and say what do you see', 'take a photo and say what do you see',
			'take picture and say what you see', 'take photo and say what you see'
		]
		
		# Simple photo taking phrases (without analysis)
		simple_photo_phrases = [
			'take photo', 'take picture', 'just take photo', 'just take picture',
			'simply take photo', 'simply take picture'
		]
		
		search_phrases = [
			'search', 'web search', 'google', 'browse', 'navigate', 'look up', 'find'
		]
		
		file_phrases = [
			'read file', 'write file', 'save', 'open file', 'load file', 'create file',
			'create a file', 'make a file', 'write to file', 'save to file', 'read from file',
			'create', 'make', 'write', 'save'
		]
		
		math_phrases = [
			'calculate', 'math', 'compute', 'solve', 'equation', 'formula'
		]
		
		voice_phrases = [
			'speak', 'voice', 'listen', 'speech', 'say', 'tell me', 'read aloud'
		]
		
		# Legacy tool keywords for backward compatibility
		tool_keywords = [
			'camera', 'photo', 'screenshot', 'stream', 'monitor',
			'llava vision', 'llava', 'vision analysis', 'realtime vision',
			'search', 'web search', 'google', 'browse', 'navigate',
			'read file', 'write file', 'save', 'open file',
			'calculate', 'math', 'compute',
			'speak', 'voice', 'listen', 'speech',
			'analyze', 'detect', 'yolo', 'object detection'
		]
		
		# If it's a simple greeting, don't process tool calls
		# Check if the input is exactly a greeting or starts with a greeting
		if (user_input_lower in simple_greetings or 
			any(user_input_lower.startswith(greeting + ' ') for greeting in simple_greetings)):
			return None
		
		# Check if AI response already contains tool calls FIRST (highest priority)
		# Try bracket format first
		pattern_brackets = r'\[TOOL:\s*(\w+)\]\s*\[PARAMS:\s*({.*?})\]'
		matches_brackets = re.findall(pattern_brackets, response, re.DOTALL)
		
		# Try no-bracket format
		pattern_no_brackets = r'TOOL:\s*(\w+)\s*PARAMS:\s*({.*?})'
		matches_no_brackets = re.findall(pattern_no_brackets, response, re.DOTALL)
		
		# Combine matches
		matches_with = matches_brackets + matches_no_brackets
		
		# Normalize matches (both formats now have same structure)
		normalized_matches = matches_with
		
		# If AI response contains tool calls, execute them and skip pattern matching
		if normalized_matches:
			for function_name, params_str in normalized_matches:
				try:
					# Handle both single and double quotes in JSON
					params_str = params_str.replace("'", '"')
					params = json.loads(params_str)
				except Exception as e:
					print(f"Error parsing params '{params_str}': {e}")
					params = {}
				tool_result = self._execute_ollama_function(function_name, params)
				results.append(tool_result)
				executed_any = True
			
			# Check for tool calls without params
			pattern_no_params = r'(?:\[TOOL:\s*(\w+)]|TOOL:\s*(\w+))'
			matches_no = re.findall(pattern_no_params, response)
			already = {name for name, _ in normalized_matches}
			# Normalize no-param matches
			normalized_no_params = []
			for match in matches_no:
				if match[0]:  # [TOOL: name] format
					normalized_no_params.append(match[0])
				elif match[1]:  # TOOL: name format
					normalized_no_params.append(match[1])
			
			remaining = [name for name in normalized_no_params if name not in already]
			for function_name in remaining:
				params = {}
				tool_result = self._execute_ollama_function(function_name, params)
				results.append(tool_result)
				executed_any = True
			
			if not executed_any:
				return None
			return "\n".join(results)
		
		# If no tool calls in AI response, continue with pattern matching
		# Enhanced command detection with natural language phrases
		
		# Check for anomaly detection stop commands
		if user_input_lower == 'q' or any(phrase in user_input_lower for phrase in stop_detection_phrases):
			from main import stop_anomaly_detection_window
			print(" Stopping anomaly detection...")
			result = stop_anomaly_detection_window()
			return f" {result}"

		# Check for batch detection on videos (higher priority than live detection)
		if any(phrase in user_input_lower for phrase in batch_detection_phrases):
			from tools.batch_anomaly_detection import batch_detect_videos
			print(" Running batch detection on all training videos...")
			batch_detect_videos(threshold_scale=5.0)
			return " Batch detection completed. Check console for detailed results."
		
		# Check for anomaly detection start commands (live camera)
		if any(phrase in user_input_lower for phrase in anomaly_detection_phrases):
			from main import start_anomaly_detection_window
			print(" Starting anomaly detection on live camera...")
			result = start_anomaly_detection_window()
			return f" Anomaly detection started.\n{result}"

		# Check for real-time vision commands (highest priority)
		if any(phrase in user_input_lower for phrase in realtime_vision_phrases):
			# Real-time vision command detected
			# Start real-time vision directly like Llama3 chat
			from main import start_llava_realtime_vision
			print(" Starting real-time vision analysis...")
			result = start_llava_realtime_vision()
			return f" Real-time vision analysis started with speech!\n{result}"
		
		# Check for camera start commands
		elif any(phrase in user_input_lower for phrase in camera_phrases):
			# Camera command detected - use LLaVA by default
			print(" Starting LLaVA real-time vision analysis...")
			from main import start_llava_realtime_vision
			result = start_llava_realtime_vision()
			return f" LLaVA real-time vision analysis started!\n{result}"
		
		# Check for combined photo + analysis commands (highest priority)
		if any(phrase in user_input_lower for phrase in photo_analysis_phrases):
			# Combined photo + analysis command detected
			return f"[TOOL: take_and_analyze_photo] [PARAMS: {{}}]"
		
		# Check for simple photo taking commands
		elif any(phrase in user_input_lower for phrase in simple_photo_phrases):
			# Simple photo command detected
			return f"[TOOL: take_camera_photo] [PARAMS: {{}}]"
		
		# Check for other capture commands
		elif any(phrase in user_input_lower for phrase in capture_phrases):
			# Other capture command detected
			return f"[TOOL: take_camera_photo] [PARAMS: {{}}]"
		
		# Check for search commands
		elif any(phrase in user_input_lower for phrase in search_phrases):
			# Search command detected
			# Extract query more intelligently
			query = user_input
			for phrase in search_phrases:
				query = query.replace(phrase, '').strip()
			if not query:
				query = user_input
			return f"[TOOL: web_search] [PARAMS: {{\"query\": \"{query}\"}}]"
		
		# Check for file commands
		elif any(phrase in user_input_lower for phrase in file_phrases):
			# File command detected
			# Extract filename and content from input using regex
			import re
			
			# Pattern for "create file called 'filename'" or "create file 'filename'" or "create filename"
			create_pattern = r"create\s+(?:a\s+)?file\s+(?:called\s+)?['\"]([^'\"]+)['\"]"
			create_match = re.search(create_pattern, user_input_lower)
			
			# If no match with quotes, try without quotes
			if not create_match:
				create_pattern2 = r"create\s+([a-zA-Z0-9._-]+)\s+with\s+(.+)"
				create_match = re.search(create_pattern2, user_input_lower)
			
			# Pattern for "read file 'filename'" or "read 'filename'"
			read_pattern = r"read\s+(?:file\s+)?['\"]([^'\"]+)['\"]"
			read_match = re.search(read_pattern, user_input_lower)
			
			# Pattern for "write file 'filename'" or "write to 'filename'"
			write_pattern = r"write\s+(?:to\s+)?(?:file\s+)?['\"]([^'\"]+)['\"]"
			write_match = re.search(write_pattern, user_input_lower)
			
			if create_match:
				# Check if this is the new pattern (filename and content in one match)
				if len(create_match.groups()) == 2:
					filename = create_match.group(1)
					content = create_match.group(2).strip()
					# If content is too short or just quotes, use default
					if len(content) < 3 or content in ['"', "'", '""', "''"]:
						content = "Sample content created by AI"
				else:
					# Original pattern (filename only)
					filename = create_match.group(1)
					# Extract content if mentioned - improved pattern
					content_pattern = r"with\s+(?:some\s+)?(?:sample\s+)?content\s*:?\s*(.*?)(?:\s*$|\s*and\s|$)"
					content_match = re.search(content_pattern, user_input_lower)
					if content_match:
						content = content_match.group(1).strip()
						# If content is too short or just quotes, use default
						if len(content) < 3 or content in ['"', "'", '""', "''"]:
							content = "Sample content created by AI"
					else:
						content = "Sample content created by AI"
				return f"[TOOL: write_file] [PARAMS: {{'path': '{filename}', 'content': '{content}'}}]"
			elif read_match:
				filename = read_match.group(1)
				return f"[TOOL: read_file] [PARAMS: {{'path': '{filename}'}}]"
			elif write_match:
				filename = write_match.group(1)
				# Extract content if mentioned - improved pattern
				content_pattern = r"with\s+(?:some\s+)?(?:sample\s+)?content\s*:?\s*(.*?)(?:\s*$|\s*and\s|$)"
				content_match = re.search(content_pattern, user_input_lower)
				if content_match:
					content = content_match.group(1).strip()
					# If content is too short or just quotes, use default
					if len(content) < 3 or content in ['"', "'", '""', "''"]:
						content = "Sample content created by AI"
				else:
					content = "Sample content created by AI"
				return f"[TOOL: write_file] [PARAMS: {{'path': '{filename}', 'content': '{content}'}}]"
		
		# Fallback to simple word-based extraction (only if no pattern matched)
		words = user_input.split()
		for i, word in enumerate(words):
			if word.lower() in ['read', 'open', 'load'] and i + 1 < len(words):
				filename = words[i + 1]
				return f"[TOOL: read_file] [PARAMS: {{'path': '{filename}'}}]"
			elif word.lower() in ['write', 'save', 'create'] and i + 1 < len(words):
				filename = words[i + 1]
				return f"[TOOL: write_file] [PARAMS: {{'path': '{filename}', 'content': 'Sample content created by AI'}}]"
		
		# Check for math commands
		if any(phrase in user_input_lower for phrase in math_phrases) or any(op in user_input for op in ['+', '-', '*', '/', '=']):
			# Math command detected
			# Extract math expression
			math_expr = user_input
			for phrase in math_phrases:
				math_expr = math_expr.replace(phrase, '').strip()
			if not math_expr:
				math_expr = user_input
			return f"[TOOL: calculator] [PARAMS: {{\"expression\": \"{math_expr}\"}}]"
		
		# Check for voice commands
		elif any(phrase in user_input_lower for phrase in voice_phrases):
			# Voice command detected - check if it's a voice mode toggle
			start_voice_commands = [
				"start voice", "enable voice", "voice on", "turn on voice",
				"voice mode", "speak mode", "listening mode", "voice input",
				"start speaking", "begin voice", "activate voice", "talk to me",
				"speak to me", "listen to me", "voice please", "speak please",
				"can you hear me", "are you listening", "let me speak"
			]
			
			stop_voice_commands = [
				"stop voice", "disable voice", "voice off", "turn off voice",
				"voice mode off", "end voice", "stop speaking", "stop listening",
				"text mode", "type mode",
			]
			if any(cmd in user_input_lower for cmd in stop_voice_commands):
				return self.set_voice_mode(False)
			if any(cmd in user_input_lower for cmd in start_voice_commands):
				return self.set_voice_mode(True)
			return self._execute_ollama_function(
				"speak_text",
				{"text": "Voice command activated"},
			)
		
		# Fallback to legacy keyword detection
		if any(keyword in user_input_lower for keyword in tool_keywords):
			# Legacy tool keyword detected
			# Force tool usage for direct requests
			if 'llava vision' in user_input_lower or 'start llava' in user_input_lower or 'llava realtime' in user_input_lower:
				# LLaVA vision command detected
				return f"[TOOL: start_llava_realtime_vision] [PARAMS: {{}}]"
			elif 'camera stream' in user_input_lower or 'start camera' in user_input_lower:
				# Camera stream command detected - use LLaVA
				print(" Starting LLaVA real-time vision analysis...")
				from main import start_llava_realtime_vision
				result = start_llava_realtime_vision()
				return f" LLaVA real-time vision analysis started!\n{result}"
			# Photo commands are handled in the main pattern matching section above
			# No need to duplicate them here
			elif 'search' in user_input_lower:
				query = user_input.replace('search', '').strip()
				return f"[TOOL: web_search] [PARAMS: {{\"query\": \"{query}\"}}]"
			elif 'calculate' in user_input_lower or any(op in user_input for op in ['+', '-', '*', '/', '=']):
				return f"[TOOL: calculator] [PARAMS: {{\"expression\": \"{user_input}\"}}]"
		
		# If no tool calls in AI response, skip pattern matching to avoid duplication
		return None

	def _execute_tool_from_string(self, tool_line: str) -> str:
		"""Parse [TOOL: name] [PARAMS: {...}] and run it (never show raw syntax to users)."""
		import json
		import re

		match = re.search(
			r"\[TOOL:\s*(\w+)\]\s*\[PARAMS:\s*({.*?})\]",
			tool_line,
			re.DOTALL,
		)
		if not match:
			return tool_line
		function_name, params_str = match.group(1), match.group(2)
		try:
			params = json.loads(params_str.replace("'", '"'))
		except Exception:
			try:
				params = json.loads(params_str)
			except Exception:
				params = {}
		if not isinstance(params, dict):
			params = {}
		return self._execute_ollama_function(function_name, params)

	def _execute_ollama_function(self, function_name: str, params: dict) -> str:
		from main import (
			analyze_image, take_camera_photo, take_and_analyze_photo,
			start_camera_stream, start_llava_realtime_vision,
			start_camera_stream_with_model_selection, start_interactive_camera_stream_with_llm,
			read_file, write_file
		)
		from tools.ollama import check_ollama_models, pull_ollama_model
		from tools.voice import speak_text, listen_for_speech
		from utils.calculator import calculator
		function_map = {
			"take_camera_photo": lambda p: take_camera_photo(p.get("filename", "photo.jpg")),
			"take_and_analyze_photo": lambda p: take_and_analyze_photo(p.get("filename", "photo.jpg"), p.get("prompt", "Describe what you see in this photo in detail.")),
			"start_camera_stream": lambda p: start_camera_stream_with_model_selection(),
			"start_camera_stream_with_model_selection": lambda p: start_camera_stream_with_model_selection(),
			"start_interactive_camera_stream_with_llm": lambda p: start_interactive_camera_stream_with_llm(p.get("duration", 0)),
			"start_yolo_camera_stream": lambda p: start_yolo_camera_stream(
				p.get("duration", 10), 
				p.get("confidence_threshold", 0.5), 
				p.get("analysis_interval", 3)
			),
			"analyze_realtime_camera": lambda p: analyze_realtime_camera(p.get("prompt", "Describe what you see in this real-time camera view."), p.get("duration", 5)),
			"monitor_camera_continuously": lambda p: monitor_camera_continuously(p.get("analysis_prompt", "Describe what you see in this camera view.")),
			"monitor_camera_with_yolo": lambda p: monitor_camera_with_yolo(p.get("confidence_threshold", 0.5), p.get("analysis_prompt", "Analyze the detected objects and scene context.")),
			"read_file": lambda p: read_file(p.get("path", "")),
			"write_file": lambda p: write_file(p.get("path", ""), p.get("content", "")),
			"speak_text": lambda p: speak_text(p.get("text", ""), p.get("rate", 200)),
			"listen_for_speech": lambda p: listen_for_speech(p.get("timeout", 5), use_whisper=True, model_name=None),
			"speak_and_listen": lambda p: self._speak_and_listen(p.get("prompt", "Please speak your request:"), p.get("timeout", 10)),
			"web_search": lambda p: self._web_search(p.get("query", p.get("q", ""))),
			"real_web_search": lambda p: self._web_search(p.get("query", p.get("q", ""))),
			"direct_web_search": lambda p: self._web_search(p.get("query", p.get("q", ""))),
			"http_get": lambda p: http_get(p.get("url", "")),
			"open_browser": lambda p: open_browser(p.get("url", "")),
			"playwright_navigate": lambda p: playwright_navigate(p.get("url", "")),
			"playwright_snapshot": lambda p: playwright_snapshot(),
			"playwright_click": lambda p: playwright_click(p.get("element_description", "")),
			"playwright_type": lambda p: playwright_type(p.get("text", ""), p.get("element_description", "input field")),
			"research_google_iterative": lambda p: self._research_google_iterative(
				p.get("query", ""), p.get("target_keyword", None), p.get("max_steps", 5), p.get("use_snapshots", True), p.get("write_result", True), p.get("result_filename", "result.md")
			),
			"analyze_image": lambda p: analyze_image(p.get("image_path", ""), p.get("prompt", "Describe what you see in this image in detail.")),
			"detect_objects_yolo": lambda p: detect_objects_yolo(p.get("image_path", ""), p.get("confidence_threshold", 0.5)),
			"detect_and_analyze_objects": lambda p: detect_and_analyze_objects(p.get("image_path", ""), p.get("confidence_threshold", 0.5), p.get("custom_prompt", None)),
			"calculator": lambda p: calculator(p.get("expression", "")),
			"switch_to_gemini": lambda p: self.switch_to_gemini(),
			"switch_to_ollama": lambda p: self.switch_to_ollama(),
			# Add some common aliases and fallbacks
			"utility": lambda p: "I don't have a specific 'utility' function. Please specify what you'd like me to help you with.",
			"help": lambda p: self.show_help(),
			"tools": lambda p: self.show_tools(),
			"test_camera": lambda p: self._test_camera(),
			"simple_camera": lambda p: self._simple_camera_test(),
			"start_llava_realtime_vision": lambda p: self._start_llava_realtime_vision(p.get("duration", 0), p.get("analysis_interval", 3.0)),
			"toggle_voice_mode": lambda p: self.toggle_voice_mode(),
		}
		if function_name in function_map:
			try:
				return function_map[function_name](params)
			except Exception as e:
				return f"Error executing {function_name}: {e}"
		return f"Unknown function: {function_name}. Available functions: {', '.join(function_map.keys())}"

	def _web_search(self, query: str) -> str:
		from tools.search import web_search
		return web_search(query)
		res_speak = speak_text(prompt)
		if "Error" in res_speak:
			return res_speak
		return listen_for_speech(timeout, use_whisper=True, model_name=None)

	def _research_google_iterative(self, query: str, target_keyword: str | None, max_steps: int, use_snapshots: bool, write_result: bool, result_filename: str) -> str:
		from main import research_google_iterative
		return research_google_iterative(query, target_keyword, max_steps, use_snapshots, write_result, result_filename)

	# Removed Gemini processing method - using Ollama only

	def clear_history(self):
		"""Clear conversation history from both memory systems."""
		# Clear legacy conversation history
		self.conversation_history = []
		
		# Clear persistent memory for current thread
		if self.memory:
			# Create a new thread to effectively clear the conversation
			new_thread_id = self.memory.create_new_thread("New Conversation")
			print(f"[OK] Conversation history cleared. New thread: {new_thread_id}")
		else:
			print("Conversation history cleared.")
	
	def start_fresh_conversation(self):
		"""Start a completely fresh conversation with no memory of previous context."""
		if self.memory:
			# Create a new thread for fresh start
			new_thread_id = self.memory.create_new_thread("Fresh Start")
			print(f"🆕 Fresh conversation started. Thread: {new_thread_id}")
			return new_thread_id
		else:
			print("[WARNING] Persistent memory not available")
			return None
	
	def get_memory_stats(self):
		"""Get memory usage statistics."""
		if self.memory:
			stats = self.memory.get_memory_stats()
			print("[INFO] Memory Statistics:")
			print(f"   Messages: {stats['message_count']}")
			print(f"   Threads: {stats['thread_count']}")
			print(f"   Summaries: {stats['summary_count']}")
			print(f"   Database Size: {stats['database_size_mb']} MB")
			print(f"   Current Thread: {stats['current_thread_id']}")
			return stats
		else:
			print("[WARNING] Persistent memory not available")
			return None
	
	def list_conversations(self, limit: int = 10):
		"""List recent conversation threads."""
		if self.memory:
			conversations = self.memory.get_recent_conversations(limit)
			print("📝 Recent Conversations:")
			for i, conv in enumerate(conversations, 1):
				current_marker = " (CURRENT)" if conv['thread_id'] == self.memory.current_thread_id else ""
				print(f"   {i}. {conv['title']} ({conv['message_count']} messages){current_marker}")
				print(f"      Thread ID: {conv['thread_id']}")
				print(f"      Last activity: {datetime.fromtimestamp(conv['last_activity']).strftime('%Y-%m-%d %H:%M')}")
			
			# Suggest switching to the thread with most messages
			if len(conversations) > 1:
				most_messages = max(conversations, key=lambda x: x['message_count'])
				if most_messages['thread_id'] != self.memory.current_thread_id:
					print(f"[TIP] Use '/switch {most_messages['thread_id']}' to switch to the main conversation")
			
			return conversations
		else:
			print("[WARNING] Persistent memory not available")
			return []
	
	def switch_conversation(self, thread_id: str):
		"""Switch to a different conversation thread."""
		if self.memory:
			if self.memory.switch_thread(thread_id):
				total_messages = len(self.memory.get_conversation_history(thread_id=thread_id))
				print(f"[OK] Switched to conversation: {thread_id}")
				print(f"[INFO] This thread has {total_messages} messages")
				
				# Show recent context from this thread
				recent_context = self.memory.get_conversation_history(thread_id=thread_id, limit=5)
				if recent_context:
					print("[INFO] Recent context from this thread:")
					for i, msg in enumerate(recent_context[-3:], 1):
						print(f"   {i}. {msg['role']}: {msg['content'][:50]}...")
				return True
			else:
				print(f"[ERROR] Conversation not found: {thread_id}")
				return False
		else:
			print("[WARNING] Persistent memory not available")
			return False
	
	def save_preferences(self, preferences: Dict[str, Any]):
		"""Save user preferences to persistent memory."""
		if self.memory:
			self.memory.save_user_preferences(preferences)
			print("[OK] Preferences saved")
			
			# Update local preferences
			if 'voice_mode' in preferences:
				self.voice_mode = preferences['voice_mode']
		else:
			print("[WARNING] Persistent memory not available")
	
	def get_preferences(self):
		"""Get current user preferences."""
		if self.memory:
			return self.memory.get_user_preferences()
		else:
			return {
				'voice_mode': self.voice_mode,
				'voice_provider': 'edge',
				'voice_rate': 200,
				'preferred_model': 'llama3'
			}
	
	def debug_memory_context(self, test_message: str = "whats my name"):
		"""Debug the memory context being loaded."""
		if self.memory:
			context = self.memory.get_context_for_current_message(test_message, limit=10)
			print(f"🔍 Debug: Context for '{test_message}':")
			for i, msg in enumerate(context, 1):
				print(f"   {i}. {msg['role']}: {msg['content'][:80]}...")
			
			# Also show extracted key information
			key_info = self._extract_key_information(context)
			if key_info:
				print(f"\n🔑 Extracted Key Information: {key_info}")
			else:
				print("\n🔑 No key information extracted")
			
			return context
		else:
			print("[WARNING] Persistent memory not available")
			return []
	
	def _extract_key_information(self, conversation_history: List[Dict[str, Any]]) -> str:
		"""Extract key information from conversation history to help AI maintain consistency."""
		key_info = []
		
		# Look for name information
		user_name = None
		organization_name = None
		friend_name = None
		creator_info = None
		
		
		for msg in conversation_history:
			content = msg["content"].lower()
			
			# Extract user name
			if "my name is" in content and msg["role"] == "user":
				user_name = msg["content"].split("my name is")[-1].strip()
			elif "i am" in content and msg["role"] == "user" and "name" in content:
				user_name = msg["content"].split("i am")[-1].strip()
			
			# Extract organization name
			if "my organization name is" in content and msg["role"] == "user":
				organization_name = msg["content"].split("my organization name is")[-1].strip()
			elif "organization name is" in content and msg["role"] == "user":
				organization_name = msg["content"].split("organization name is")[-1].strip()
			elif "my organization is" in content and msg["role"] == "user":
				organization_name = msg["content"].split("my organization is")[-1].strip()
			elif "organization is" in content and msg["role"] == "user":
				organization_name = msg["content"].split("organization is")[-1].strip()
			
			# Extract friend name
			if "my friend" in content and "name is" in content and msg["role"] == "user":
				friend_name = msg["content"].split("name is")[-1].strip()
			elif "friend" in content and "name is" in content and msg["role"] == "user":
				friend_name = msg["content"].split("name is")[-1].strip()
			elif "my friend is" in content and msg["role"] == "user":
				friend_name = msg["content"].split("my friend is")[-1].strip()
			elif "friend is" in content and msg["role"] == "user":
				friend_name = msg["content"].split("friend is")[-1].strip()
			elif "friends name is" in content and msg["role"] == "user":
				friend_name = msg["content"].split("friends name is")[-1].strip()
			elif "my friends name is" in content and msg["role"] == "user":
				friend_name = msg["content"].split("my friends name is")[-1].strip()
			
			# Extract creator information
			if "created by" in content and msg["role"] == "user":
				creator_info = msg["content"].split("created by")[-1].strip()
			elif "who created you" in content and msg["role"] == "user":
				# Look for assistant's response about creator
				next_msg_idx = conversation_history.index(msg) + 1
				if next_msg_idx < len(conversation_history):
					next_msg = conversation_history[next_msg_idx]
					if next_msg["role"] == "assistant":
						creator_info = next_msg["content"]
		
		# Build context summary
		if user_name:
			key_info.append(f"User's name: {user_name}")
		if organization_name:
			key_info.append(f"User's organization: {organization_name}")
		if friend_name:
			key_info.append(f"User's friend: {friend_name}")
		if creator_info:
			key_info.append(f"AI creator: {creator_info}")
		
		
		return "; ".join(key_info) if key_info else ""

	def _is_personal_info_question(self, user_input: str) -> bool:
		"""Check if the user is asking about personal information that requires context."""
		user_input_lower = user_input.lower().strip()
		
		# Only inject context for these specific question patterns
		personal_question_patterns = [
			"what is my name",
			"whats my name",
			"what is my organization name",
			"whats my organization name",
			"what is my friend's name",
			"whats my friends name",
			"what is my friends name",
			"what do you know about me",
			"who am i",
			"who are i",
			"what am i doing",
			"what was i doing",
			"what have i been doing",
			"what did i ask",
			"what did we talk about",
			"what were we discussing",
		]
		
		is_personal = any(pattern in user_input_lower for pattern in personal_question_patterns)
		
		
		return is_personal
	

	def _get_fallback_context(self, user_input: str) -> str:
		"""Fallback method to search database directly for specific information."""
		if not self.memory:
			return None
		
		user_input_lower = user_input.lower().strip()
		context_parts = []
		
		try:
			import sqlite3
			with sqlite3.connect(self.memory.db_path) as conn:
				cursor = conn.cursor()
				
				# Search for name information
				if "name" in user_input_lower and "my" in user_input_lower:
					cursor.execute("""
						SELECT content FROM conversations 
						WHERE thread_id = ? AND role = 'user' 
						AND (content LIKE '%my name is%' OR content LIKE '%i am%')
						ORDER BY timestamp DESC LIMIT 10
					""", (self.memory.current_thread_id,))
					
					for row in cursor.fetchall():
						content = row[0].lower()
						if "my name is" in content:
							name = content.split("my name is")[-1].strip()
							if name and len(name) < 50:  # Reasonable name length
								context_parts.append(f"User's name: {name}")
								break
						elif "i am" in content and "name" in content:
							name = content.split("i am")[-1].strip()
							if name and len(name) < 50:
								context_parts.append(f"User's name: {name}")
								break
				
				# Search for organization information
				if "organization" in user_input_lower:
					cursor.execute("""
						SELECT content FROM conversations 
						WHERE thread_id = ? AND role = 'user' 
						AND content LIKE '%organization%'
						ORDER BY timestamp DESC LIMIT 10
					""", (self.memory.current_thread_id,))
					
					for row in cursor.fetchall():
						content = row[0].lower()
						if "organization name is" in content:
							org = content.split("organization name is")[-1].strip()
							if org and len(org) < 50:
								context_parts.append(f"User's organization: {org}")
								break
						elif "organization is" in content:
							org = content.split("organization is")[-1].strip()
							if org and len(org) < 50:
								context_parts.append(f"User's organization: {org}")
								break
				
				# Search for friend information
				if "friend" in user_input_lower:
					cursor.execute("""
						SELECT content FROM conversations 
						WHERE thread_id = ? AND role = 'user' 
						AND content LIKE '%friend%'
						ORDER BY timestamp DESC LIMIT 10
					""", (self.memory.current_thread_id,))
					
					for row in cursor.fetchall():
						content = row[0].lower()
						if "friend" in content and "name is" in content:
							friend = content.split("name is")[-1].strip()
							if friend and len(friend) < 50:
								context_parts.append(f"User's friend: {friend}")
								break
						elif "friend is" in content:
							friend = content.split("friend is")[-1].strip()
							if friend and len(friend) < 50:
								context_parts.append(f"User's friend: {friend}")
								break
		
		except Exception as e:
			print(f"Error in fallback context: {e}")
		
		# If no context found from database, return None to let AI handle naturally
		return "; ".join(context_parts) if context_parts else None

	def _auto_switch_to_main_thread(self):
		"""Automatically switch to the thread with the most messages (main conversation)."""
		if not self.memory:
			return
		
		try:
			# Get all conversations
			conversations = self.memory.get_recent_conversations(limit=50)
			if len(conversations) <= 1:
				return  # Only one thread or no threads
			
			# Find the thread with the most messages
			main_thread = max(conversations, key=lambda x: x['message_count'])
			current_thread = self.memory.current_thread_id
			
			# Switch if we're not already on the main thread
			if main_thread['thread_id'] != current_thread:
				print(f"[INFO] Auto-switching to main conversation thread...")
				print(f"   From: {current_thread} ({next((c['message_count'] for c in conversations if c['thread_id'] == current_thread), 0)} messages)")
				print(f"   To: {main_thread['thread_id']} ({main_thread['message_count']} messages)")
				
				if self.memory.switch_thread(main_thread['thread_id']):
					print(f"[OK] Switched to main conversation thread")
					# Ensure we stay on this thread for all new messages
					self.memory.current_thread_id = main_thread['thread_id']
				else:
					print(f"[ERROR] Failed to switch to main thread")
		except Exception as e:
			print(f"[WARNING] Auto-switch failed: {e}")

	def switch_to_ollama(self):
		from main import OLLAMA_AVAILABLE
		if not OLLAMA_AVAILABLE:
			return "Cannot use Ollama: Ollama not available. Install with: pip install ollama"
		try:
			import ollama
			ollama.list()
			from main import model_config
			print("Using Ollama model")
			return "Using Ollama model"
		except Exception as e:
			return f"Cannot use Ollama: Connection failed. Make sure Ollama is running: ollama serve. Error: {e}"

	def get_model_status(self):
		from main import model_config, OLLAMA_AVAILABLE
		status = model_config.get_provider_info()
		if OLLAMA_AVAILABLE:
			try:
				import ollama
				models = ollama.list()
				status["ollama_models"] = [model['name'] for model in models['models']]
			except Exception:
				status["ollama_models"] = []
		else:
			status["ollama_models"] = []
		return status

	def set_voice_mode(self, enabled: bool) -> str:
		"""Turn voice mode on or off; returns a user-facing confirmation."""
		from main import VOICE_AVAILABLE

		if self.voice_mode == enabled:
			if enabled:
				return (
					"Voice mode is already on. Tap the microphone button in the chat bar and speak — "
					"your browser will turn speech into text."
				)
			return "Voice mode is already off. You can type messages as usual."

		self.voice_mode = enabled
		status = "enabled" if enabled else "disabled"
		print(f"Voice mode {status}.")

		if not VOICE_AVAILABLE:
			if enabled:
				return (
					"Voice mode enabled. Tap the microphone button next to the chat box and speak — "
					"I'll listen and reply. (Speech runs in your browser on the web app.)"
				)
			return "Voice mode disabled. You can type your messages normally."

		if enabled:
			try:
				from tools.voice import get_default_voice_provider, speak_text

				provider = get_default_voice_provider()
				speak_text(
					"Voice mode is on. What would you like to know?",
					provider=provider,
				)
			except Exception as e:
				print(f"Voice test failed: {e}")
				self.voice_mode = False
				return f"Could not enable voice mode: {e}"
			return "Voice mode enabled. I'm listening — speak your request."

		print("Switching to text mode.")
		return "Voice mode disabled. You can type your requests now."

	def toggle_voice_mode(self) -> str:
		return self.set_voice_mode(not self.voice_mode)

	def get_voice_input(self, prompt: str = "Please speak your request:") -> str:
		if not self.voice_available:
			return "Voice functionality not available."
		if self.voice_mode:
			try:
				from tools.voice import get_default_voice_provider
				
				# Get current voice provider and use enhanced voice
				provider = get_default_voice_provider()
				speak_text(prompt, provider=provider)
			except Exception as e:
				print(f"Could not speak prompt: {e}")
			
			# Try voice input with better error handling
			voice_result = listen_for_speech(10, use_whisper=True, model_name=None)
			
			# Check if voice input was successful
			if (voice_result and 
				voice_result != "Voice functionality not available." and
				"No speech detected" not in voice_result and
				"Could not understand" not in voice_result and
				"Speech recognition service error" not in voice_result and
				"Speech recognition failed" not in voice_result and
				"Microphone error" not in voice_result and
				"Error with speech-to-text" not in voice_result):
				
				# Check for voice mode commands with more natural patterns
				voice_text_lower = voice_result.strip().lower()
				
				# More natural stop voice patterns
				stop_voice_patterns = [
					# Direct commands
					"stop voice", "stop talking", "stop speaking", "stop listening",
					"turn off voice", "disable voice", "voice off", "mute voice",
					"exit voice", "quit voice", "end voice", "no more voice",
					
					# Natural conversational patterns
					"that's enough", "enough talking", "stop now", "be quiet",
					"shut up", "quiet down", "stop it", "cut it out",
					"no more", "that's all", "all done", "finished",
					"okay stop", "ok stop", "alright stop", "that's good",
					"good enough", "i'm done", "we're done", "that's it",
					
					# Mode switching
					"switch to text", "go to text", "text mode", "text input",
					"type instead", "let me type", "i'll type", "typing mode",
					"i want to type", "let me write", "i'll write",
					
					# Polite requests
					"please stop", "can you stop", "would you stop", "stop please",
					"enough please", "that's enough please", "stop talking please",
					"could you stop", "would you please stop", "please be quiet"
				]
				
				# More natural start voice patterns
				start_voice_patterns = [
					# Direct commands
					"start voice", "enable voice", "voice on", "turn on voice",
					"voice mode", "speak mode", "listening mode", "voice input",
					"start speaking", "begin voice", "activate voice",
					
					# Natural conversational patterns
					"talk to me", "speak to me", "listen to me", "hear me",
					"voice please", "speak please", "talk please", "listen please",
					"can you hear me", "are you listening", "voice mode please",
					"hey listen", "listen up", "pay attention", "over here",
					"can you talk", "will you speak", "please talk", "please speak",
					
					# Mode switching
					"switch to voice", "go to voice", "voice input", "speak mode",
					"let me speak", "i want to speak", "speaking mode",
					"i want to talk", "let me talk", "i'll speak", "i'll talk"
				]
				
				# Check for stop voice patterns
				if any(pattern in voice_text_lower for pattern in stop_voice_patterns):
					print(f"\n[VOICE] Heard: '{voice_result}'")
					from utils.loading import start_persistent_loading, stop_persistent_loading
					start_persistent_loading("Switching to text mode...")
					self.toggle_voice_mode()  # This will turn off voice mode
					stop_persistent_loading("Switched to text mode!")
					# Return a special marker that indicates we should exit voice mode
					return "VOICE_MODE_DISABLED"
				elif any(pattern in voice_text_lower for pattern in start_voice_patterns):
					print(f"\n[VOICE] Heard: '{voice_result}'")
					from utils.loading import start_persistent_loading, stop_persistent_loading
					import time
					start_persistent_loading("Voice mode is already active!")
					time.sleep(1)  # Show loading for a moment
					stop_persistent_loading("Voice mode is already active!")
					return "I'm already listening! You can speak your requests directly."
				
				return voice_result
			else:
				# Voice input failed, offer fallback without repeating prompt
				print(f"Voice input issue: {voice_result}")
				from utils.loading import print_loading_dots
				print_loading_dots("Switching to text input for this turn...")
				return input("You: ")
		
		return input(f"{prompt} ")

	def speak_response(self, text: str):
		if self.voice_mode and self.voice_available:
			import threading
			try:
				from tools.voice import get_default_voice_provider
				
				# Get current voice provider
				provider = get_default_voice_provider()
				
				# Wait for complete response before speaking with enhanced voice
				thread = threading.Thread(target=lambda: speak_text(text, provider=provider), daemon=True)
				thread.start()
				# Don't wait for completion - let it run in background
			except Exception as e:
				print(f"Voice error: {e}")

	def show_help(self):
		from main import model_config, WHISPER_AVAILABLE
		voice_status = "enabled" if self.voice_mode else "disabled"
		current_provider = self.model_config.current_provider
		current_model = model_config.get_current_model()
		help_text = f"""
Available commands:
  /help     - Show this help message
  /tools    - List available tools
  /clear    - Clear conversation history
  /voice    - Toggle voice mode (currently {voice_status})
  /voice-diagnose - Diagnose voice system issues
  /voices   - List available TTS voices
  /voice-set <id> [rate] - Set voice and speech rate
  /voice-providers - List all voice providers and voices
  /voice-provider <name> - Set voice provider (auto, pyttsx3, gtts, edge)
  /voice-provider - Show current voice provider
  /voice-test - Test all voice providers
  /voice-install - Show voice dependency installation guide
  /whisper-model - Show current Whisper model
  /whisper-model <name> - Set Whisper model (tiny, base, small, medium, large)
  /model    - Show current model status
  /workflow - Show LangGraph workflow status
  
Memory Commands:
  /memory   - Show memory statistics
  /conversations - List recent conversations
  /switch <thread_id> - Switch to a conversation thread
  /main     - Auto-switch to the main conversation thread
  /fresh    - Start a completely fresh conversation
  /debug-memory - Debug memory context loading
  /preferences - Show current preferences
  /save-prefs - Save current preferences
  
  /exit     - Exit the chat

Current AI Model: {current_provider.upper()} ({current_model})

Enhanced Features:
 LangGraph Workflows - Intelligent task processing
  [CAMERA] Camera Analysis - YOLO + AI vision (DeepSeek or Gemini)
  Smart Intent Recognition - Automatic tool selection
  Persistent Memory - Conversations saved across sessions
  [TOOLS] Tool Orchestration - Seamless tool integration
  [CHAT] Context-Aware Responses - Memory of conversation
 Voice Interaction - Speech recognition and text-to-speech
 {'[VOICE] Whisper Integration - Enhanced speech recognition accuracy' if WHISPER_AVAILABLE else 'WARNING: Whisper not available - Install with: pip install openai-whisper'}

Camera Commands:
  "start camera stream" - Start LLaVA real-time vision analysis
  "start llava vision" - LLaVA-only realtime vision analysis (no YOLO required)
  "take photo" - Take a single photo and analyze it

Voice Commands:
  "speak and listen" - Interactive voice conversation
  "transcribe audio <file>" - Transcribe audio file with Whisper
  "start voice" - Enable voice mode (speak to activate)
  "stop voice" - Disable voice mode (return to text input)

Note: This system uses Ollama for local AI processing with LangGraph workflows.
{'Whisper provides enhanced speech recognition accuracy for voice interactions.' if WHISPER_AVAILABLE else 'Install Whisper for better voice recognition: pip install openai-whisper ffmpeg-python'}
"""
		print(help_text)

	def show_tools(self):
		"""Show available tools and their descriptions."""
		tools_text = """
Available Tools:

Camera Functions:
  - take_camera_photo: Take a photo with the webcam
  - take_and_analyze_photo: Take a photo and analyze it
  - start_camera_stream: Start LLaVA real-time vision analysis
  - start_llava_realtime_vision: Start LLaVA-only realtime vision analysis (no YOLO required)
  - analyze_realtime_camera: Analyze real-time camera feed
  - monitor_camera_continuously: Monitor camera continuously
  - start_yolo_camera_stream: Start YOLO-powered camera stream
  - monitor_camera_with_yolo: Monitor camera with YOLO detection

File Operations:
  - read_file: Read a text file
  - write_file: Write a text file

Voice Functions:
  - speak_text: Convert text to speech
  - listen_for_speech: Listen for voice input
  - speak_and_listen: Interactive voice conversation

Web Functions:
  - web_search: Efficient search (used for "research" commands)
  - search_with_browser: Multi-link browser search with data collection (used for "search" commands)
  - http_get: Fetch web pages

Playwright MCP Functions:
  - playwright_navigate: Navigate to a URL
  - playwright_snapshot: Take a snapshot of the current page
  - playwright_click: Click on an element
  - playwright_type: Type text into an element

Analysis Functions:
  - analyze_image: Analyze an image
  - detect_objects_yolo: Detect objects with YOLO
  - detect_and_analyze_objects: Detect and analyze objects

Utility Functions:
  - calculator: Perform calculations
  - research_google_iterative: Iterative Google research

Model Management:
  - switch_to_gemini: Switch to Gemini model
  - switch_to_ollama: Switch to Ollama model
"""
		print(tools_text)

	def show_workflow_status(self):
		"""Show LangGraph workflow status and capabilities."""
		status_icon = "[OK]" if LANGGRAPH_AVAILABLE else "[X]"
		status_text = "Active" if LANGGRAPH_AVAILABLE else "Not Available"
		
		workflow_text = f"""
LangGraph Workflow Status:
========================

LangGraph Availability: {status_icon} {status_text}

 Conversation Workflow:
  - Intent Recognition: {status_icon} {status_text}
  - Tool Selection: {status_icon} {status_text}
  - Tool Execution: {status_icon} {status_text}
  - Response Generation: {status_icon} {status_text}
  - Voice Output: {status_icon} {status_text}

[CAMERA] Camera Workflow:
  - Image Capture: {status_icon} {status_text}
  - YOLO Detection: {status_icon} {status_text}
  - LLaVA Vision Analysis: {status_icon} {status_text}
  - Description Generation: {status_icon} {status_text}
  - Voice Announcement: {status_icon} {status_text}

[VIDEO] Real-time Camera Monitoring:
  - Continuous Video Capture: {status_icon} {status_text}
  - Real-time YOLO Detection: {status_icon} {status_text}
  - Live LLaVA Analysis: {status_icon} {status_text}
  - Object Change Detection: {status_icon} {status_text}
  - Voice Alerts: {status_icon} {status_text}

[SEARCH] Enhanced Search Workflow:
  - Google Search: {status_icon} {status_text}
  - Link Selection: {status_icon} {status_text}
  - Page Navigation: {status_icon} {status_text}
  - Content Analysis: {status_icon} {status_text}
  - Iterative Search: {status_icon} {status_text}

[SYSTEM] Workflow Features:
  - State Persistence: {status_icon} Memory-based
  - Error Handling: {status_icon} Graceful fallbacks
  - Step Tracking: {status_icon} Progress monitoring
  - Tool Orchestration: {status_icon} Seamless integration
  - Context Awareness: {status_icon} Conversation memory

[TIPS] Try these enhanced commands:
  - "Take a photo and analyze it"
  - "Start real-time camera monitoring"
  - "Monitor camera continuously with YOLO"
  - "Search for information about AI" (real browser search with multi-link analysis)
  - "Research machine learning" (efficient search for research)
  - "Search with browser python programming" (explicit multi-link browser search)
  - "Browser search machine learning" (explicit browser search with data collection)
  - "Calculate 15 * 23 + 45"
  - "Read the README file"
  - "What can you see in the camera?"

{' To enable LangGraph workflows, install: pip install langgraph langchain' if not LANGGRAPH_AVAILABLE else ''}
"""
		print(workflow_text)