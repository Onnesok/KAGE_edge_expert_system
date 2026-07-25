from pathlib import Path
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Feature availability flags are still determined in main at import-time.

# Configuration constants
OLLAMA_MODEL = os.getenv("KAGE_MAIN_MODEL", "qwen3:8b")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "llava:latest")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-2.0-flash")
GEMINI_WEB_MODEL = os.getenv("GEMINI_WEB_MODEL", "gemini-2.0-flash")
OLLAMA_MEDICAL_MODEL = os.getenv("OLLAMA_MEDICAL_MODEL", "medllama2:7b")
STORE_MEDICAL_IN_MEMORY = os.getenv("STORE_MEDICAL_IN_MEMORY", "true").lower() == "true"
ROOT = Path(__file__).resolve().parent
MAX_STEPS = 10

# WiFi Network Configuration
MOCHI_SSID = os.getenv("MOCHI_SSID", "Grax_server")  # Mochi hardware network SSID
MOCHI_PASSWORD = os.getenv("MOCHI_PASSWORD", "12345678")  # Mochi network password
REGULAR_WIFI_SSID = os.getenv("REGULAR_WIFI_SSID", "")  # Preferred regular WiFi SSID (optional, leave empty for auto)
ENABLE_WIFI_AUTO_SWITCH = os.getenv("ENABLE_WIFI_AUTO_SWITCH", "true").lower() == "true"  # Enable automatic WiFi switching

# Mochi Hardware Configuration
MOCHI_SERVER_IP = os.getenv("MOCHI_SERVER_IP", "192.168.4.1")  # Mochi ESP32 server IP address
ENABLE_MOCHI_DATA_FETCH = os.getenv("ENABLE_MOCHI_DATA_FETCH", "true").lower() == "true"  # Enable automatic Mochi data fetching


class ModelConfig:
	def __init__(self):
		self.current_provider = "ollama"  # Only Ollama now
		self.ollama_model = OLLAMA_MODEL
		self.ollama_medical_model = OLLAMA_MEDICAL_MODEL
		self.ollama_vision_model = OLLAMA_VISION_MODEL
		self.ollama_base_url = "http://localhost:11434"
		self.gemini_api_key = GEMINI_API_KEY
		self.gemini_text_model = GEMINI_TEXT_MODEL
		self.gemini_web_model = GEMINI_WEB_MODEL

	def get_current_model(self) -> str:
		return self.ollama_model

	def get_provider_info(self):
		return {
			"current_provider": self.current_provider,
			"ollama_model": self.ollama_model,
			"ollama_medical_model": self.ollama_medical_model,
			"ollama_vision_model": self.ollama_vision_model,
			"ollama_base_url": self.ollama_base_url,
		}


