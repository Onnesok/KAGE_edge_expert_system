import threading
import time
import tempfile
import os
from pathlib import Path

# Global variables for announce function
_announce_lock = threading.Lock()
_last_announce_time = 0.0
_last_announce_text = ""

# Global Whisper model cache
_whisper_model_cache = None
_whisper_model_name = "medium"  # Options: tiny, base, small, medium, large

# Global voice provider settings
_default_voice_provider = "auto"  # auto, pyttsx3, gtts, edge

def speak_text(text: str, rate: int = 200, voice_id: int = None, volume: float = 0.8, provider: str = "auto") -> str:
	"""Enhanced speak function with multiple voice providers."""
	try:
		# Try enhanced voice system first if available
		if provider == "auto" or provider in ["gtts", "edge"]:
			try:
				from tools.enhanced_voice import speak_enhanced, get_voice_provider
				
				# Use current provider or try best available
				if provider == "auto":
					try:
						current_provider = get_voice_provider()
						if current_provider in ["gtts", "edge"]:
							provider = current_provider
						else:
							provider = "edge"  # Default to Edge TTS for better quality
					except:
						provider = "edge"  # Default to Edge TTS for better quality
				
				if provider == "gtts":
					return speak_enhanced(text, "gtts", language="en", slow=False)
				elif provider == "edge":
					return speak_enhanced(text, "edge", voice_name="en-US-AriaNeural")
			except ImportError:
				pass  # Fall back to pyttsx3
			except Exception as e:
				print(f"Enhanced voice failed, falling back to system voice: {e}")
		
		# Fallback to pyttsx3 (system voices)
		import pyttsx3
		engine = pyttsx3.init()
		
		# Set voice properties
		engine.setProperty('rate', rate)
		engine.setProperty('volume', volume)
		
		# Set voice if specified
		if voice_id is not None:
			voices = engine.getProperty('voices')
			if voices and 0 <= voice_id < len(voices):
				engine.setProperty('voice', voices[voice_id].id)
		
		engine.say(text)
		engine.runAndWait()
		engine.stop()
		return "Spoken successfully"
	except Exception as e:
		return f"Error with TTS: {e}"


def speak_text_async(text: str, rate: int = 200, provider: str = "auto") -> None:
	def _run():
		try:
			# Try enhanced voice system first
			if provider == "auto" or provider in ["gtts", "edge"]:
				try:
					from tools.enhanced_voice import speak_enhanced, get_voice_provider
					
					if provider == "auto":
						try:
							current_provider = get_voice_provider()
							if current_provider in ["gtts", "edge"]:
								provider = current_provider
							else:
								provider = "edge"
						except:
							provider = "edge"
					
					if provider == "gtts":
						speak_enhanced(text, "gtts", language="en", slow=False)
						return
					elif provider == "edge":
						speak_enhanced(text, "edge", voice_name="en-US-AriaNeural")
						return
				except:
					pass  # Fall back to pyttsx3
			
			# Fallback to pyttsx3
			import pyttsx3
			engine = pyttsx3.init()
			engine.setProperty('rate', rate)
			engine.say(text)
			engine.runAndWait()
			engine.stop()
		except Exception:
			pass
	threading.Thread(target=_run, daemon=True).start()


def get_whisper_model(model_name: str = None):
	"""Get or load Whisper model with caching and retry logic."""
	global _whisper_model_cache, _whisper_model_name
	
	# Use current global model if no specific model requested
	if model_name is None:
		model_name = _whisper_model_name
	
	if _whisper_model_cache is None or _whisper_model_name != model_name:
		try:
			import whisper
			from utils.loading import print_loading_dots
			print_loading_dots(f"Loading Whisper model: {model_name}")
			
			# Try to load with retry logic for network issues
			max_retries = 3
			for attempt in range(max_retries):
				try:
					_whisper_model_cache = whisper.load_model(model_name)
					_whisper_model_name = model_name
					print(f"SUCCESS: Whisper model {model_name} loaded successfully")
					break
				except Exception as e:
					if "connection" in str(e).lower() or "network" in str(e).lower() or "timeout" in str(e).lower():
						if attempt < max_retries - 1:
							print(f"WARNING: Network error (attempt {attempt + 1}/{max_retries}): {e}")
							from utils.loading import print_loading_dots
							print_loading_dots("Retrying in 5 seconds...", 1.0)
							import time
							time.sleep(5)
							continue
						else:
							raise Exception(f"Failed to download model after {max_retries} attempts. Try using a smaller model like 'tiny' or 'base'")
					else:
						raise e
			
		except ImportError:
			raise ImportError("Whisper not available. Install with: pip install openai-whisper")
		except Exception as e:
			raise Exception(f"Failed to load Whisper model: {e}")
	
	return _whisper_model_cache


def listen_for_speech_whisper(timeout: int = 5, model_name: str = None) -> str:
	"""Enhanced speech recognition using Whisper for better accuracy."""
	# Import loading functions at the top to ensure they're always available
	from utils.loading import start_persistent_loading, stop_persistent_loading
	
	try:
		import speech_recognition as sr
		import whisper
		import numpy as np
		
		recognizer = sr.Recognizer()
		
		# Check microphone availability
		try:
			with sr.Microphone() as source:
				print("[VOICE] Microphone detected, adjusting for ambient noise...")
				recognizer.adjust_for_ambient_noise(source, duration=0.5)  # Shorter adjustment time
				recognizer.energy_threshold = 300  # Lower energy threshold for better sensitivity
				recognizer.dynamic_energy_threshold = True
				print("[LISTEN] Listening for speech...")
				audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=timeout + 5)
		except OSError as e:
			if "No default input device" in str(e):
				return "No microphone detected. Please check your microphone connection and permissions."
			elif "Invalid device" in str(e):
				return "Microphone device error. Please check your audio settings."
			else:
				return f"Microphone error: {e}"
		
		start_persistent_loading("Processing speech with Whisper...")
		
		# Use current global model if no specific model requested
		if model_name is None:
			model_name = _whisper_model_name
		
		# Convert audio to numpy array for Whisper
		try:
			# Get audio properties
			sample_rate = audio.sample_rate
			sample_width = audio.sample_width
			
			# Convert based on sample width
			if sample_width == 1:  # 8-bit
				audio_data = np.frombuffer(audio.frame_data, dtype=np.uint8)
				audio_float = (audio_data.astype(np.float32) - 128.0) / 128.0
			elif sample_width == 2:  # 16-bit
				audio_data = np.frombuffer(audio.frame_data, dtype=np.int16)
				audio_float = audio_data.astype(np.float32) / 32768.0
			elif sample_width == 4:  # 32-bit
				audio_data = np.frombuffer(audio.frame_data, dtype=np.int32)
				audio_float = audio_data.astype(np.float32) / 2147483648.0
			else:
				# Fallback to 16-bit assumption
				audio_data = np.frombuffer(audio.frame_data, dtype=np.int16)
				audio_float = audio_data.astype(np.float32) / 32768.0
			
			# Resample to 16kHz if needed (Whisper expects 16kHz)
			if sample_rate != 16000:
				try:
					import librosa
					audio_float = librosa.resample(audio_float, orig_sr=sample_rate, target_sr=16000)
				except ImportError:
					# If librosa is not available, try simple resampling
					import scipy.signal
					audio_float = scipy.signal.resample(audio_float, int(len(audio_float) * 16000 / sample_rate))
				except Exception as e:
					print(f"WARNING: Resampling failed: {e}, using original sample rate")
					# Continue with original sample rate - Whisper might still work
			
		except Exception as e:
			print(f"WARNING: Audio conversion error: {e}")
			# Fallback to simple conversion
			audio_data = np.frombuffer(audio.frame_data, dtype=np.int16)
			audio_float = audio_data.astype(np.float32) / 32768.0
		
		# Get Whisper model
		model = get_whisper_model(model_name)
		
		# Transcribe with Whisper
		try:
			result = model.transcribe(audio_float, language="en")
			text = result["text"].strip()
		except Exception as e:
			print(f"WARNING: Whisper transcription error: {e}")
			# Try with different parameters
			try:
				result = model.transcribe(audio_float, language="en", fp16=False)
				text = result["text"].strip()
			except Exception as e2:
				print(f"WARNING: Whisper transcription retry failed: {e2}")
				raise e2
		
		if text:
			stop_persistent_loading("Speech recognized!")
			print(f"SUCCESS: Speech recognized using Whisper ({model_name})")
			return text
		else:
			stop_persistent_loading("No speech detected")
			return "No speech detected or unclear audio"
		
	except ImportError as e:
		stop_persistent_loading("Whisper not available")
		return f"Whisper not available: {e}. Install with: pip install openai-whisper"
	except Exception as e:
		stop_persistent_loading("Error occurred")
		return f"Error with Whisper speech recognition: {e}"


def listen_for_speech(timeout: int = 5, use_whisper: bool = True, model_name: str = None) -> str:
	"""Enhanced speech recognition with Whisper fallback to traditional methods."""
	# Import loading functions at the top to ensure they're always available
	from utils.loading import start_persistent_loading, stop_persistent_loading
	
	if use_whisper:
		# Try Whisper first
		result = listen_for_speech_whisper(timeout, model_name)
		if not result.startswith("Error") and not result.startswith("No speech") and not result.startswith("Whisper not available"):
			return result
		print("WARNING: Whisper failed, falling back to traditional recognition...")
	
	# Fallback to traditional speech recognition
	try:
		import speech_recognition as sr
		recognizer = sr.Recognizer()
		
		# Check microphone availability
		try:
			with sr.Microphone() as source:
				print(" Microphone detected, adjusting for ambient noise...")
				recognizer.adjust_for_ambient_noise(source, duration=0.5)  # Shorter adjustment time
				recognizer.energy_threshold = 300  # Lower energy threshold for better sensitivity
				recognizer.dynamic_energy_threshold = True
				print(" Listening for speech...")
				audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=timeout + 5)
		except OSError as e:
			if "No default input device" in str(e):
				return "No microphone detected. Please check your microphone connection and permissions."
			elif "Invalid device" in str(e):
				return "Microphone device error. Please check your audio settings."
			else:
				return f"Microphone error: {e}"
		
		start_persistent_loading("Processing speech...")
		
		# Try multiple recognition services for better reliability
		# Only include services that are available
		recognition_services = []
		
		# Always try Google first (most reliable)
		recognition_services.append(("Google", lambda: recognizer.recognize_google(audio)))
		
		# Check if other services are available by testing their imports
		try:
			import speech_recognition as sr
			# Test if Google Cloud is available
			if hasattr(recognizer, 'recognize_google_cloud'):
				recognition_services.append(("Google Cloud", lambda: recognizer.recognize_google_cloud(audio)))
		except:
			pass
		
		try:
			import speech_recognition as sr
			# Test if Sphinx is available
			if hasattr(recognizer, 'recognize_sphinx'):
				# Test if PocketSphinx is actually installed
				try:
					import pocketsphinx
					recognition_services.append(("Sphinx", lambda: recognizer.recognize_sphinx(audio)))
				except ImportError:
					pass  # PocketSphinx not available
		except:
			pass
		
		last_error = None
		services_tried = []
		
		for service_name, service_func in recognition_services:
			services_tried.append(service_name)
			try:
				text = service_func()
				if text and text.strip():
					stop_persistent_loading("Speech recognized!")
					print(f"SUCCESS: Speech recognized using {service_name}")
					return text.strip()
			except sr.UnknownValueError:
				last_error = f"No speech detected or unclear audio"
				continue
			except sr.RequestError as e:
				last_error = f"Recognition service error ({service_name}): {e}"
				continue
			except Exception as e:
				last_error = f"Unexpected error with {service_name}: {e}"
				continue
		
		# If all services failed, provide helpful feedback
		stop_persistent_loading("Recognition failed")
		if len(services_tried) == 1:
			return f"Speech recognition failed using {services_tried[0]}. {last_error}"
		else:
			return f"Speech recognition failed using all available services ({', '.join(services_tried)}). {last_error}"
		
	except ImportError as e:
		stop_persistent_loading("Library not available")
		return f"Speech recognition library not available: {e}. Install with: pip install speechrecognition pyaudio"
	except Exception as e:
		stop_persistent_loading("Unexpected error")
		return f"Unexpected error with speech recognition: {e}"


def announce(text: str, rate: int = 200, min_interval_seconds: float = 3.0, dedup_seconds: float = 10.0, provider: str = "auto") -> None:
	"""Speak short updates in the background with basic rate-limiting and de-duplication.

	- min_interval_seconds: minimum time between any two announcements
	- dedup_seconds: if the text is same as last and within this window, skip
	- provider: voice provider to use (auto, pyttsx3, gtts, edge)
	"""
	try:
		import pyttsx3
		VOICE_AVAILABLE = True
	except ImportError:
		VOICE_AVAILABLE = False
	
	if not VOICE_AVAILABLE:
		return
	global _last_announce_time, _last_announce_text
	now = time.time()
	with _announce_lock:
		if now - _last_announce_time < min_interval_seconds:
			return
		if text.strip() and text.strip() == _last_announce_text.strip() and (now - _last_announce_time) < dedup_seconds:
			return
		_last_announce_time = now
		_last_announce_text = text.strip()
	# Keep announcements concise
	short = text.strip()
	if len(short) > 160:
		short = short[:157] + "..."
	speak_text_async(short, rate=rate, provider=provider)


def diagnose_voice_system() -> str:
	"""Diagnose voice system components and provide troubleshooting information."""
	diagnostics = []
	
	# Check TTS (Text-to-Speech)
	try:
		import pyttsx3
		engine = pyttsx3.init()
		voices = engine.getProperty('voices')
		diagnostics.append("[OK] TTS (pyttsx3): Available")
		diagnostics.append(f"   - Available voices: {len(voices) if voices else 0}")
		engine.stop()
	except ImportError:
		diagnostics.append("[X] TTS (pyttsx3): Not installed")
	except Exception as e:
		diagnostics.append(f"WARNING: TTS (pyttsx3): Error - {e}")
	
	# Check Whisper
	try:
		import whisper
		diagnostics.append("[OK] Whisper: Available")
		
		# Check available models
		available_models = ["tiny", "base", "small", "medium", "large"]
		diagnostics.append(f"   - Available models: {', '.join(available_models)}")
		
		# Test model loading
		try:
			model = whisper.load_model("tiny")  # Test with smallest model
			diagnostics.append("[OK] Whisper: Model loading test successful")
			del model  # Clean up
		except Exception as e:
			diagnostics.append(f"WARNING: Whisper: Model loading test failed - {e}")
			
	except ImportError:
		diagnostics.append("[X] Whisper: Not installed (install with: pip install openai-whisper)")
	except Exception as e:
		diagnostics.append(f"WARNING: Whisper: Error - {e}")
	
	# Check Speech Recognition
	try:
		import speech_recognition as sr
		recognizer = sr.Recognizer()
		diagnostics.append("[OK] Speech Recognition: Available")
		
		# Check available recognition services
		available_services = ["Google (default)"]
		
		if hasattr(recognizer, 'recognize_google_cloud'):
			available_services.append("Google Cloud")
		
		if hasattr(recognizer, 'recognize_sphinx'):
			try:
				import pocketsphinx
				available_services.append("Sphinx (PocketSphinx)")
			except ImportError:
				available_services.append("Sphinx (PocketSphinx not installed)")
		
		diagnostics.append(f"   - Available services: {', '.join(available_services)}")
		
		# Check microphone
		try:
			with sr.Microphone() as source:
				diagnostics.append("[OK] Microphone: Detected")
				# Test microphone level
				recognizer.adjust_for_ambient_noise(source, duration=0.5)
				diagnostics.append("[OK] Microphone: Ambient noise adjusted")
		except OSError as e:
			if "No default input device" in str(e):
				diagnostics.append("[X] Microphone: No default input device")
			else:
				diagnostics.append(f"[X] Microphone: Error - {e}")
		except Exception as e:
			diagnostics.append(f"WARNING: Microphone: Unexpected error - {e}")
			
	except ImportError:
		diagnostics.append("[X] Speech Recognition: Not installed")
	except Exception as e:
		diagnostics.append(f"WARNING: Speech Recognition: Error - {e}")
	
	# Check PyAudio
	try:
		import pyaudio
		p = pyaudio.PyAudio()
		device_count = p.get_device_count()
		diagnostics.append(f"[OK] PyAudio: Available ({device_count} audio devices)")
		
		# List audio devices
		devices = []
		for i in range(device_count):
			info = p.get_device_info_by_index(i)
			if info['maxInputChannels'] > 0:  # Input device
				devices.append(f"   - {info['name']} (Channels: {info['maxInputChannels']})")
		
		if devices:
			diagnostics.append("   Input devices:")
			diagnostics.extend(devices[:5])  # Show first 5 devices
		else:
			diagnostics.append("   WARNING: No input devices found")
		
		p.terminate()
	except ImportError:
		diagnostics.append("[X] PyAudio: Not installed")
	except Exception as e:
		diagnostics.append(f"WARNING: PyAudio: Error - {e}")
	
	# Check FFmpeg (required for Whisper)
	try:
		import ffmpeg
		diagnostics.append("[OK] FFmpeg: Available")
	except ImportError:
		diagnostics.append("[X] FFmpeg: Not available (install with: pip install ffmpeg-python)")
	except Exception as e:
		diagnostics.append(f"WARNING: FFmpeg: Error - {e}")
	
	# Overall status
	core_components = ["TTS", "Speech Recognition", "Microphone", "PyAudio"]
	enhanced_components = ["Whisper", "FFmpeg"]
	
	core_good = all("[OK]" in line for line in diagnostics if any(x in line for x in core_components))
	enhanced_good = all("[OK]" in line for line in diagnostics if any(x in line for x in enhanced_components))
	
	if core_good and enhanced_good:
		diagnostics.append("\nSUCCESS: Voice system is fully functional with Whisper enhancement!")
	elif core_good:
		diagnostics.append("\nSUCCESS: Voice system is functional (basic mode)")
		diagnostics.append("TIP: For enhanced accuracy, install Whisper: pip install openai-whisper ffmpeg-python")
	else:
		diagnostics.append("\nTROUBLESHOOTING: Troubleshooting needed:")
		diagnostics.append("   1. Install missing packages: pip install pyttsx3 speechrecognition pyaudio")
		diagnostics.append("   2. For enhanced accuracy: pip install openai-whisper ffmpeg-python")
		diagnostics.append("   3. Check microphone permissions in system settings")
		diagnostics.append("   4. Ensure microphone is not being used by another application")
		diagnostics.append("   5. Try different microphone if available")
	
	return "\n".join(diagnostics)


def set_whisper_model(model_name: str = "base") -> str:
	"""Set the Whisper model to use for speech recognition."""
	global _whisper_model_name, _whisper_model_cache
	
	valid_models = ["tiny", "base", "small", "medium", "large"]
	if model_name not in valid_models:
		return f"Invalid model. Available models: {', '.join(valid_models)}"
	
	try:
		# Clear the cache to force reload
		_whisper_model_cache = None
		_whisper_model_name = model_name
		
		# Test if the model can be loaded
		model = get_whisper_model(model_name)
		return f"SUCCESS: Whisper model set to: {model_name}"
	except Exception as e:
		return f"ERROR: Failed to set Whisper model: {e}"


def get_whisper_model_info() -> str:
	"""Get information about the current Whisper model."""
	global _whisper_model_cache, _whisper_model_name
	
	if _whisper_model_cache is None:
		return f"Whisper model not loaded. Current setting: {_whisper_model_name}"
	
	return f"Whisper model: {_whisper_model_name} (loaded)"


def transcribe_audio_file(file_path: str, model_name: str = None) -> str:
	"""Transcribe an audio file using Whisper."""
	try:
		import whisper
		import os
		
		if not os.path.exists(file_path):
			return f"Audio file not found: {file_path}"
		
		model = get_whisper_model(model_name)
		result = model.transcribe(file_path)
		return result["text"].strip()
		
	except ImportError:
		return "Whisper not available. Install with: pip install openai-whisper"
	except Exception as e:
		return f"Error transcribing audio file: {e}"


def list_available_voices() -> str:
	"""List all available TTS voices."""
	try:
		import pyttsx3
		engine = pyttsx3.init()
		voices = engine.getProperty('voices')
		
		if not voices:
			return "No voices available"
		
		voice_list = []
		for i, voice in enumerate(voices):
			voice_list.append(f"{i}: {voice.name} ({voice.languages[0] if voice.languages else 'Unknown'})")
		
		engine.stop()
		return "Available voices:\n" + "\n".join(voice_list)
		
	except Exception as e:
		return f"Error listing voices: {e}"


def set_voice_preferences(voice_id: int = None, rate: int = 200, volume: float = 0.8) -> str:
	"""Set voice preferences for TTS."""
	try:
		import pyttsx3
		engine = pyttsx3.init()
		voices = engine.getProperty('voices')
		
		# Validate voice_id
		if voice_id is not None:
			if not voices or voice_id < 0 or voice_id >= len(voices):
				engine.stop()
				return f"Invalid voice ID. Available range: 0-{len(voices)-1 if voices else 0}"
		
		# Test the settings
		engine.setProperty('rate', rate)
		engine.setProperty('volume', volume)
		if voice_id is not None:
			engine.setProperty('voice', voices[voice_id].id)
		
		# Test with a short phrase
		engine.say("Voice test")
		engine.runAndWait()
		engine.stop()
		
		voice_name = voices[voice_id].name if voice_id is not None and voices else "Default"
		return f"SUCCESS: Voice preferences set: {voice_name}, Rate: {rate}, Volume: {volume}"
		
	except Exception as e:
		return f"Error setting voice preferences: {e}"


def set_default_voice_provider(provider: str = "auto") -> str:
	"""Set the default voice provider for all voice functions."""
	global _default_voice_provider
	
	valid_providers = ["auto", "pyttsx3", "gtts", "edge"]
	if provider not in valid_providers:
		return f"Invalid provider. Available: {', '.join(valid_providers)}"
	
	_default_voice_provider = provider
	
	# Also set in enhanced voice system if available
	try:
		from tools.enhanced_voice import set_voice_provider
		if provider in ["gtts", "edge"]:
			set_voice_provider(provider)
	except ImportError:
		pass
	
	return f"SUCCESS: Default voice provider set to: {provider}"


def get_default_voice_provider() -> str:
	"""Get the current default voice provider."""
	return _default_voice_provider


def speak_and_listen(prompt: str = "Please speak your request:", timeout: int = 10, use_whisper: bool = True, provider: str = "auto") -> str:
	"""Speak a prompt and then listen for a response."""
	try:
		import pyttsx3
		import speech_recognition as sr
		VOICE_AVAILABLE = True
	except ImportError:
		VOICE_AVAILABLE = False
	
	if not VOICE_AVAILABLE:
		return "Voice functionality not available. Install pyttsx3, speechrecognition, and pyaudio."
	
	try:
		# Speak the prompt with enhanced voice
		speak_result = speak_text(prompt, provider=provider)
		if "Error" in speak_result:
			return speak_result
		
		# Listen for response with Whisper (use current model)
		listen_result = listen_for_speech(timeout, use_whisper=use_whisper, model_name=None)
		return f"Prompt spoken: {prompt}\nUser response: {listen_result}"
		
	except Exception as e:
		return f"Error with speak and listen: {e}"


