import base64
import threading
from pathlib import Path

try:
    import ollama
    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False

ROOT = Path(__file__).resolve().parents[1]

def safe_path(p: str) -> Path:
    """Ensure path is within project root for security."""
    candidate = (ROOT / p).resolve()
    # Check if the resolved path is within the project root
    try:
        candidate.relative_to(ROOT)
    except ValueError:
        raise ValueError("Access outside project root is not allowed")
    return candidate

def call_llava_model(messages: list, model_name: str = "llava") -> str:
    """Call LLaVA vision model with messages."""
    if not OLLAMA_AVAILABLE:
        return "Ollama not available. Install with: pip install ollama"
    
    try:
        # Convert messages to Ollama format
        ollama_messages = []
        for msg in messages:
            if isinstance(msg, dict):
                if "role" in msg and "content" in msg:
                    ollama_messages.append({
                        "role": msg["role"],
                        "content": msg["content"]
                    })
        
        # Call LLaVA model
        response = ollama.chat(model=model_name, messages=ollama_messages)
        return response['message']['content']
        
    except Exception as e:
        return f"LLaVA model error: {e}"


def call_ollama_model_streaming(messages: list, model_name: str = None, model_config=None):
    """Call Ollama model with streaming for immediate response."""
    if not OLLAMA_AVAILABLE:
        yield "Ollama not available. Install with: pip install ollama"
        return
    
    try:
        if model_name is None:
            model_name = model_config.ollama_model
        
        # Convert messages to Ollama format
        ollama_messages = []
        for msg in messages:
            if isinstance(msg, dict):
                if "role" in msg and "content" in msg:
                    ollama_messages.append({
                        "role": msg["role"],
                        "content": msg["content"]
                    })
                elif "parts" in msg:
                    # Handle Gemini format
                    content = ""
                    for part in msg["parts"]:
                        if isinstance(part, str):
                            content += part
                        elif hasattr(part, 'text'):
                            content += part.text
                    ollama_messages.append({
                        "role": "user" if msg.get("role") == "user" else "assistant",
                        "content": content
                    })
        
        # Call Ollama with streaming and optimized parameters for speed
        response = ollama.chat(
            model=model_name,
            messages=ollama_messages,
            stream=True,
            options={
                'temperature': 0.7,
                'top_p': 0.9,
                'num_ctx': 2048,
                'num_predict': 256,  # Reduced for faster responses
                'repeat_penalty': 1.1,
                'stop': ['\n\n', 'Human:', 'User:', 'Assistant:'],
                'num_thread': 4,  # Use multiple threads for faster processing
                'num_gpu': 1,     # Use GPU if available
                'num_batch': 512  # Batch size for processing
            }
        )
        
        # Yield streaming response
        for chunk in response:
            if 'message' in chunk and 'content' in chunk['message']:
                yield chunk['message']['content']
        
    except Exception as e:
        yield f"Error calling Ollama model: {e}"

def call_ollama_model_streaming_with_voice(messages: list, model_name: str = None, model_config=None):
    """Call Ollama model with streaming and immediate voice output."""
    if not OLLAMA_AVAILABLE:
        yield "Ollama not available. Install with: pip install ollama"
        return
    
    try:
        if model_name is None:
            model_name = model_config.ollama_model
        
        # Convert messages to Ollama format
        ollama_messages = []
        for msg in messages:
            if isinstance(msg, dict):
                if "role" in msg and "content" in msg:
                    ollama_messages.append({
                        "role": msg["role"],
                        "content": msg["content"]
                    })
                elif "parts" in msg:
                    # Handle Gemini format
                    content = ""
                    for part in msg["parts"]:
                        if isinstance(part, str):
                            content += part
                        elif hasattr(part, 'text'):
                            content += part.text
                    ollama_messages.append({
                        "role": "user" if msg.get("role") == "user" else "assistant",
                        "content": content
                    })
        
        # Call Ollama with streaming and optimized parameters for speed
        response = ollama.chat(
            model=model_name,
            messages=ollama_messages,
            stream=True,
            options={
                'temperature': 0.7,
                'top_p': 0.9,
                'num_ctx': 2048,
                'num_predict': 256,  # Reduced for faster responses
                'repeat_penalty': 1.1,
                'stop': ['\n\n', 'Human:', 'User:', 'Assistant:'],
                'num_thread': 4,  # Use multiple threads for faster processing
                'num_gpu': 1,     # Use GPU if available
                'num_batch': 512  # Batch size for processing
            }
        )
        
        # Start voice synthesis as soon as first text appears
        import threading
        
        voice_engine = None
        voice_text = ""
        voice_lock = threading.Lock()
        voice_started = False
        
        def speak_text():
            nonlocal voice_text, voice_engine, voice_started
            print("[VOICE] Voice thread started")
            
            if not voice_engine:
                try:
                    # Use enhanced voice system
                    from tools.voice import speak_text as enhanced_speak_text, get_default_voice_provider
                    provider = get_default_voice_provider()
                    voice_engine = "enhanced"  # Mark as using enhanced voice
                    voice_started = True
                    print(" Enhanced voice engine initialized")
                except Exception as e:
                    print(f"  Enhanced voice initialization failed: {e}")
                    voice_engine = None
                    voice_started = False
                    return
            
            # Wait for text to accumulate
            import time
            max_wait = 3.0  # Maximum wait time
            check_interval = 0.1  # Check every 0.1 seconds
            waited = 0
            
            last_spoken_length = 0
            
            while waited < max_wait:
                time.sleep(check_interval)
                waited += check_interval
                
                with voice_lock:
                    current_length = len(voice_text)
                    print(f"[DEBUG] Voice check {waited:.1f}s: {current_length} chars, text: '{voice_text[:30]}...'")
                    
                    # Start speaking immediately when we have some text (sync with display)
                    if voice_text and current_length >= 5 and last_spoken_length == 0:
                        try:
                            # Speak the current text as it streams
                            clean_text = voice_text.replace('\n', ' ').replace('*', '').replace('_', '')
                            
                            # Don't limit length - speak everything as it comes
                            if clean_text.strip():
                                print(f"\n Speaking (sync): {clean_text[:30]}...")
                                
                                # Use enhanced voice
                                from tools.voice import speak_text as enhanced_speak_text, get_default_voice_provider
                                provider = get_default_voice_provider()
                                enhanced_speak_text(clean_text, provider=provider)
                                
                                last_spoken_length = current_length
                                print(" Voice sync completed")
                                return  # Exit after speaking once
                        except Exception as e:
                            print(f"  Voice error: {e}")
                            return
            
            print("  Voice timeout - no text received in time")
        
        # Yield streaming response and accumulate text for voice
        for chunk in response:
            if 'message' in chunk and 'content' in chunk['message']:
                content = chunk['message']['content']
                yield content
                
                # Accumulate text for voice (but don't speak yet)
                with voice_lock:
                    voice_text += content
        
        # Speak after all text is finished streaming
        if voice_text:
            try:
                # Use enhanced voice system
                from tools.voice import speak_text, get_default_voice_provider
                
                # Clean up text for speech
                clean_text = voice_text.replace('\n', ' ').replace('*', '').replace('_', '')
                
                # Use enhanced voice
                provider = get_default_voice_provider()
                speak_text(clean_text, provider=provider)
            except Exception as e:
                print(f"  Voice error: {e}")
        
    except Exception as e:
        yield f"Error calling Ollama model: {e}"

def call_ollama_model(messages: list, model_name: str = None, model_config=None) -> str:
    """Call Ollama model with messages."""
    if not OLLAMA_AVAILABLE:
        return "Ollama not available. Install with: pip install ollama"
    
    try:
        if model_name is None:
            model_name = model_config.ollama_model
        
        # Convert messages to Ollama format
        ollama_messages = []
        for msg in messages:
            if isinstance(msg, dict):
                if "role" in msg and "content" in msg:
                    ollama_messages.append({
                        "role": msg["role"],
                        "content": msg["content"]
                    })
                elif "parts" in msg:
                    # Handle Gemini format
                    content = ""
                    for part in msg["parts"]:
                        if isinstance(part, str):
                            content += part
                        elif hasattr(part, 'text'):
                            content += part.text
                    ollama_messages.append({
                        "role": "user" if msg.get("role") == "user" else "assistant",
                        "content": content
                    })
        
        # Call Ollama with streaming for immediate response
        response = ollama.chat(
            model=model_name,
            messages=ollama_messages,
            stream=True,  # Enable streaming for immediate response
            options={
                'temperature': 0.7,
                'top_p': 0.9,
                'num_ctx': 2048,
                'num_predict': 256,  # Reduced for faster responses
                'repeat_penalty': 1.1,
                'stop': ['\n\n', 'Human:', 'User:', 'Assistant:'],
                'num_thread': 4,  # Use multiple threads for faster processing
                'num_gpu': 1,     # Use GPU if available
                'num_batch': 512  # Batch size for processing
            }
        )
        
        # Collect streaming response
        full_response = ""
        for chunk in response:
            if 'message' in chunk and 'content' in chunk['message']:
                content = chunk['message']['content']
                full_response += content
                print(content, end='', flush=True)  # Print immediately as it streams
        
        print()  # New line after streaming
        return full_response
        
    except Exception as e:
        return f"Error calling Ollama model: {e}"

def analyze_image_with_ollama(image_path: str, prompt: str = "Describe what you see in this image in detail.", model_config=None) -> str:
    """Analyze an image using Ollama with LLaVA vision capabilities."""
    if not OLLAMA_AVAILABLE:
        return "Ollama not available. Install with: pip install ollama"
    
    try:
        # Check if file exists
        img_path = safe_path(image_path)
        if not img_path.exists():
            return f"Error: Image file '{image_path}' not found"
        
        # Read image directly without resizing to avoid permission issues
        print(f"[CAMERA] Reading image: {img_path}")
        with open(img_path, 'rb') as img_file:
            img_data = base64.b64encode(img_file.read()).decode('utf-8')
        
        # Use LLaVA vision model for image analysis
        vision_model = model_config.ollama_vision_model if model_config else "llava:latest"
        
        print(f"Analyzing image with LLaVA vision model: {vision_model}")
        
        # Call Ollama with image using LLaVA with timeout
        print(f"Sending image to LLaVA model...")
        
        import threading
        import time
        
        result = [None]
        error = [None]
        
        def call_ollama():
            try:
                response = ollama.chat(
                    model=vision_model,
                    messages=[
                        {
                            "role": "user",
                            "content": prompt,
                            "images": [img_data]
                        }
                    ],
                    stream=False,
                    options={
                        'temperature': 0.7,
                        'top_p': 0.9,
                        'num_ctx': 2048
                    }
                )
                result[0] = response['message']['content']
            except Exception as e:
                error[0] = e
        
        # Run in thread with timeout
        thread = threading.Thread(target=call_ollama)
        thread.daemon = True
        thread.start()
        thread.join(timeout=60)  # Increased to 60 second timeout for better performance
        
        if thread.is_alive():
            return "Error: LLaVA analysis timed out after 60 seconds. The image might be too complex or the model is busy."
        
        if error[0]:
            return f"Error analyzing image with LLaVA: {error[0]}"
        
        if result[0]:
            print(f"Received response from LLaVA")
            return result[0]
        else:
            return "Error: No response received from LLaVA model"
        
    except Exception as e:
        return f"Error analyzing image with LLaVA: {e}"

def take_and_analyze_photo_ollama(filename: str = "photo.jpg", prompt: str = "Describe what you see in this photo in detail.", take_camera_photo=None, model_config=None) -> str:
    """Take a photo with the webcam and analyze it with Ollama Vision."""
    try:
        # Take photo first
        photo_result = take_camera_photo(filename)
        if "Error" in photo_result:
            return photo_result
        
        # Analyze the photo with Ollama
        analysis_result = analyze_image_with_ollama(f"camera/{filename}", prompt, model_config)
        
        return f"Photo taken and analyzed with Ollama:\n\n{analysis_result}"
        
    except Exception as e:
        return f"Error taking and analyzing photo with Ollama: {e}"

def check_ollama_models() -> str:
    """Check available Ollama models."""
    if not OLLAMA_AVAILABLE:
        return "Ollama not available. Install with: pip install ollama"
    
    try:
        models = ollama.list()
        model_names = [model['name'] for model in models['models']]
        
        if model_names:
            return f"Available Ollama models: {', '.join(model_names)}"
        else:
            return "No Ollama models found. Install models with: ollama pull <model_name>"
            
    except Exception as e:
        return f"Error checking Ollama models: {e}"

def pull_ollama_model(model_name: str = "llama3.2:3b") -> str:
    """Pull an Ollama model."""
    if not OLLAMA_AVAILABLE:
        return "Ollama not available. Install with: pip install ollama"
    
    try:
        print(f"Pulling Ollama model: {model_name}")
        print("This may take several minutes...")
        
        ollama.pull(model_name)
        return f"Successfully pulled model: {model_name}"
        
    except Exception as e:
        return f"Error pulling Ollama model: {e}"


def analyze_video_frame_with_ollama(frame_base64: str, prompt: str = "Describe what you see in this real-time video frame in detail.", model_config=None) -> str:
	"""Analyze a real-time video frame using Ollama with LLaVA vision capabilities."""
	if not OLLAMA_AVAILABLE:
		return "Ollama not available. Install with: pip install ollama"
	
	try:
		print(f"Analyzing real-time video frame with LLaVA...")
		
		# Validate base64 data first
		if not frame_base64 or len(frame_base64) < 100:
			return "Invalid frame data - base64 encoding failed"
		
		# Prepare the image data for Ollama - just use base64 without data URL prefix
		# Ollama expects just the base64 string, not the full data URL
		image_data = frame_base64
		
		print(f"[DEBUG] Frame data size: {len(frame_base64)} characters")
		print(f"[DEBUG] Base64 preview: {frame_base64[:50]}...")
		
		# Call Ollama with timeout using threading
		result_container = [None]
		error_container = [None]
		
		def ollama_call():
			try:
				from utils.loading import start_persistent_loading, stop_persistent_loading
				start_persistent_loading("Calling Ollama with LLaVA model...")
				result = ollama.chat(
					model='llava:7b',
					messages=[
						{
							'role': 'user',
							'content': prompt,
							'images': [image_data]
						}
					]
				)
				stop_persistent_loading("Ollama response received")
				print(f" Ollama response received")
				result_container[0] = result['message']['content']
			except Exception as e:
				stop_persistent_loading("Ollama call failed")
				print(f"ERROR: Ollama call error: {e}")
				error_container[0] = str(e)
		
		# Start the Ollama call in a separate thread with timeout
		thread = threading.Thread(target=ollama_call)
		thread.daemon = True
		thread.start()
		thread.join(timeout=60)  # 60 second timeout for real-time processing
		
		if thread.is_alive():
			return "LLaVA real-time analysis timeout - continuing with YOLO analysis"
		
		if error_container[0]:
			return f"LLaVA real-time analysis error: {error_container[0]}"
		
		if result_container[0]:
			return result_container[0]
		else:
			return "LLaVA real-time analysis completed but no result received"
			
	except Exception as e:
		return f"Error in real-time video frame analysis: {e}"
