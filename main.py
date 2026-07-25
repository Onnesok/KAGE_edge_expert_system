#!/usr/bin/env python3
"""
Interactive Agentic AI Chat with Ollama
=======================================

A conversational agent that can understand your requests and execute actions
using tools like file operations, web search, camera analysis, and more.

Usage:
    python main.py

Commands:
    /help     - Show available commands
    /tools    - List available tools
    /clear    - Clear conversation history
    /exit     - Exit the chat
"""

# Suppress OpenCV warnings globally
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="cv2")
warnings.filterwarnings("ignore", message=".*MSMF.*")

# Standard library imports
import os
import sys
import threading
import time
from pathlib import Path

# Third-party imports

# Computer vision and image processing
try:
    import cv2
    CV_AVAILABLE = True
except ImportError:
    CV_AVAILABLE = False
    print("Computer vision libraries not available. Install with: pip install opencv-python")

# Voice processing
try:
    import pyttsx3
    import speech_recognition as sr
    VOICE_AVAILABLE = True
except ImportError:
    VOICE_AVAILABLE = False
    print("Voice libraries not available. Install with: pip install pyttsx3 speechrecognition pyaudio")

# Whisper for enhanced speech recognition
try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    print("Whisper not available. Install with: pip install openai-whisper ffmpeg-python")


# YOLO object detection
try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
    # Global YOLO model cache for faster initialization
    _yolo_model_cache = None
except ImportError:
    YOLO_AVAILABLE = False
    print("YOLO not available. Install with: pip install ultralytics torch torchvision")
    _yolo_model_cache = None

# Ollama local models
try:
    import ollama
    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False
    print("Ollama not available. Install with: pip install ollama")

# Local imports
from config import ROOT, ModelConfig
from agents.chat_agent import ChatAgent
from tools.ollama import analyze_image_with_ollama
from tools.fs import read_text_file as read_file, write_text_file as write_file

# Global model configuration
model_config = ModelConfig()

 # Initialize enhanced voice system
try:
    from tools.voice import set_default_voice_provider
    set_default_voice_provider("edge")  # Set to Edge TTS for better quality
except Exception as e:
    print(f"Voice system initialization: {e}")


# ============================================================================
# TOOL IMPLEMENTATIONS
# ============================================================================

# Core image analysis function
def analyze_image(image_path: str, prompt: str = "Describe what you see in this image in detail.", use_deepseek: bool = False) -> str:
	"""Analyze an image using LLaVA vision model or DeepSeek."""
	try:
		print(f"Analyzing image: {image_path}")
		print(f"Prompt: {prompt}")
		if use_deepseek:
			print(f"Using: LLaVA (DeepSeek fallback)")
			return analyze_image_with_deepseek(image_path, prompt)
		else:
			print(f"Using: LLaVA")
			return analyze_image_with_ollama(image_path, prompt, model_config=model_config)
	except Exception as e:
		error_msg = f"Error analyzing image: {e}"
		print(f"Error: {error_msg}")
		return error_msg

# Camera functions
def take_camera_photo(filename: str = "photo.jpg") -> str:
    """Delegates to tools.camera.capture_camera_image."""
    from tools.camera import capture_camera_image as cam_capture_photo
    return cam_capture_photo(filename)

def take_and_analyze_photo(filename: str = "photo.jpg", prompt: str = "Describe what you see in this photo in detail.") -> str:
    """Take a photo and analyze it in one step."""
    # Take photo first
    photo_result = take_camera_photo(filename)
    if "Error" in photo_result:
        return photo_result

    # Analyze the photo
    analysis_result = analyze_image(f"camera/{filename}", prompt)

    return f"Photo taken and analyzed:\n\n{analysis_result}"

def get_yolo_model():
    """Get cached YOLO model or load it if not cached."""
    global _yolo_model_cache
    if _yolo_model_cache is None and YOLO_AVAILABLE:
        print("Loading YOLO model (first time)...")
        _yolo_model_cache = YOLO('models/yolov8n.pt')
        print("YOLO model loaded and cached")
    return _yolo_model_cache

def start_camera_stream(duration: int = 0, analysis_interval: int = 10, use_deepseek: bool = False) -> str:
    """Start YOLO detection window with continuous camera stream."""
    try:
        print(f"Starting YOLO detection window with continuous camera stream...")
        print("Opening YOLO detection window with real-time object detection...")
        print("Window will stay open until you close it (no time limit)")
        print("YOLO provides real-time object detection with bounding boxes")
        print("Lightning-fast processing with instant responses")
        print("Press 'q' to quit the camera window")

        # Start the YOLO detection window in background thread
        result = start_yolo_detection_window(confidence_threshold=0.6)

        print(f"YOLO detection window started: {result}")
        return f"""YOLO Detection Window with Continuous Camera Stream Started!

 CAMERA WINDOW FEATURES:
- Real-time YOLO object detection with bounding boxes
- Colored bounding boxes (Green/Yellow/Orange based on confidence)
- Object labels with confidence scores
- Live FPS counter and status information
- Continuous camera stream (no time limit)
- Background thread operation (main chat remains responsive)

 DETECTION FEATURES:
- YOLOv8 nano model for optimal speed
- Real-time object detection and tracking
- Confidence-based color coding
- Professional bounding box display
- Live performance metrics

 SYSTEM STATUS: ACTIVE
 YOLO DETECTION WINDOW: Running continuously
 MAIN CHAT: Remains responsive

Press 'q' in the YOLO window to quit the camera stream."""

    except Exception as e:
        error_msg = f"Camera stream error: {e}"
        print(f"Error: {error_msg}")
        return error_msg

def start_yolo_detection_window(confidence_threshold: float = 0.5) -> str:
    """Start YOLO detection window with bounding boxes in a separate thread."""
    try:
        print(" Starting YOLO detection window in background thread...")

        # Import threading
        import threading

        # Create and start the YOLO detection thread
        yolo_thread = threading.Thread(
            target=_yolo_detection_thread,
            args=(confidence_threshold,),
            daemon=False,  # Non-daemon thread for OpenCV compatibility
            name="YOLODetectionThread"
        )

        yolo_thread.start()

        print(" YOLO detection window started in background thread")
        print(" YOLO detection window is now running independently")
        print(" Main chat interface remains responsive")
        print("  Note: YOLO window will close when you press 'q' in the window")

        return " YOLO detection window started in background thread"

    except Exception as e:
        print(f"Error starting YOLO detection thread: {e}")
        return f"YOLO detection thread error: {e}"

def start_anomaly_detection_window(source: str = "0", threshold_scale: float = 1.0) -> str:
    """Start real-time anomaly detection window in a background thread."""
    try:
        print(" Starting anomaly detection window in background thread...")
        print(" Press 'q' in the window to quit.")

        # Parse source (webcam index or video file path)
        src = int(source) if str(source).isdigit() else source

        detection_thread = threading.Thread(
            target=_anomaly_detection_thread,
            args=(src, threshold_scale),
            daemon=False,  # Non-daemon for OpenCV compatibility
            name="AnomalyDetectionThread",
        )
        detection_thread.start()

        return " Anomaly detection started in background thread"
    except Exception as e:
        print(f"Error starting anomaly detection thread: {e}")
        return f"Anomaly detection thread error: {e}"

def stop_anomaly_detection_window() -> str:
    """Stop real-time anomaly detection if running."""
    try:
        from tools.anomaly_detection import stop_anomaly_detection
        return stop_anomaly_detection()
    except Exception as e:
        print(f"Error stopping anomaly detection: {e}")
        return f"Anomaly detection stop error: {e}"

def _anomaly_detection_thread(source: int | str = 0, threshold_scale: float = 1.0):
    """Anomaly detection thread function."""
    try:
        from tools.anomaly_detection import start_anomaly_detection
        start_anomaly_detection(source=source, threshold_scale=threshold_scale)
    except Exception as e:
        print(f"Error in anomaly detection thread: {e}")

def _yolo_detection_thread(confidence_threshold: float = 0.5):
    """YOLO detection window thread function - OPTIMIZED VERSION."""
    try:
        print(" Starting YOLO detection window thread...")

        # Import required modules
        import cv2
        import time
        import os

        # Import YOLO
        try:
            from ultralytics import YOLO
        except ImportError:
            print("YOLO not available. Please install ultralytics.")
            return

        # Get cached YOLO model (much faster)
        model = get_yolo_model()
        if model is None:
            print("Could not load YOLO model")
            return

        # Initialize camera with optimized settings
        print(" Opening camera...")
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("Could not open camera")
            return

        # Optimize camera settings for faster initialization
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer for lower latency
        cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)  # Disable autofocus for faster startup

        # Quick camera test without delays
        ret, test_frame = cap.read()
        if not ret:
            print("Camera test failed")
            cap.release()
            return

        print(" Camera initialized successfully")
        print(" YOLO detection with bounding boxes active")
        print("  Press 'q' to quit the detection window")

        frame_count = 0
        start_time = time.time()
        last_analysis_time = 0
        analysis_interval = 5.0  # Analyze every 5 seconds

        while True:
            ret, frame = cap.read()
            if not ret:
                print("Failed to read frame from camera")
                break

            frame_count += 1
            current_time = time.time()

            # Calculate FPS
            elapsed_time = current_time - start_time
            fps = frame_count / max(elapsed_time, 0.001)

            # Run YOLO detection
            results = model(frame, conf=confidence_threshold)

            # Track detections for analysis
            detections = []

            # Draw bounding boxes and labels
            for result in results:
                boxes = result.boxes
                if boxes is not None:
                    for box in boxes:
                        # Get box coordinates
                        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                        conf = box.conf[0].cpu().numpy()
                        cls = int(box.cls[0].cpu().numpy())

                        # Get class name
                        class_name = model.names[cls]

                        # Store detection for analysis
                        detections.append({
                            'class': class_name,
                            'confidence': conf,
                            'bbox': (int(x1), int(y1), int(x2), int(y2))
                        })

                        # Color based on confidence
                        if conf > 0.8:
                            color = (0, 255, 0)  # Green for high confidence
                        elif conf > 0.6:
                            color = (0, 255, 255)  # Yellow for medium confidence
                        else:
                            color = (0, 165, 255)  # Orange for low confidence

                        # Draw bounding box
                        cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)

                        # Draw label with background
                        label = f"{class_name}: {conf:.2f}"
                        label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0]

                        # Draw label background
                        cv2.rectangle(frame, (int(x1), int(y1) - 25),
                                    (int(x1) + label_size[0] + 10, int(y1)), color, -1)

                        # Draw label text
                        cv2.putText(frame, label, (int(x1) + 5, int(y1) - 8),
                                  cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

            # Perform AI analysis on detected objects
            if detections and current_time - last_analysis_time >= analysis_interval:
                try:
                    # Create analysis prompt
                    detection_summary = ", ".join([f"{d['class']} ({d['confidence']:.2f})" for d in detections])
                    analysis_prompt = f"Analyze this camera view. I can see: {detection_summary}. Describe what's happening in this scene in detail."

                    # Save current frame for analysis
                    temp_image_path = "temp_analysis.jpg"
                    cv2.imwrite(temp_image_path, frame)

                    # Try DeepSeek first, then fallback to LLaVA
                    analysis_result = None

                    # Try DeepSeek analysis
                    try:
                        print(f" Analyzing scene with DeepSeek: {detection_summary}")
                        analysis_result = analyze_image_with_deepseek(temp_image_path, analysis_prompt)
                        if analysis_result and "Error" not in analysis_result:
                            print(f" DeepSeek Analysis: {analysis_result[:200]}...")
                        else:
                            print(" DeepSeek analysis failed, trying LLaVA...")
                            analysis_result = None
                    except Exception as e:
                        print(f" DeepSeek error: {e}, trying LLaVA...")
                        analysis_result = None

                    # Fallback to LLaVA if DeepSeek fails
                    if not analysis_result or "Error" in analysis_result:
                        try:
                            print(f" Analyzing scene with LLaVA: {detection_summary}")
                            analysis_result = analyze_image_with_ollama(temp_image_path, analysis_prompt, model_config)
                            if analysis_result and "Error" not in analysis_result:
                                print(f" LLaVA Analysis: {analysis_result[:200]}...")
                            else:
                                print(" LLaVA analysis also failed")
                        except Exception as e:
                            print(f" LLaVA error: {e}")

                    # Clean up temp file
                    if os.path.exists(temp_image_path):
                        os.remove(temp_image_path)

                    last_analysis_time = current_time

                except Exception as e:
                    print(f" Analysis error: {e}")
                    last_analysis_time = current_time

            # Add status information
            cv2.putText(frame, "YOLO + AI ANALYSIS", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
            cv2.putText(frame, f"FPS: {fps:.1f}",
                       (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.putText(frame, f"Confidence: {confidence_threshold}",
                       (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.putText(frame, f"Frames: {frame_count}",
                       (10, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.putText(frame, f"Detections: {len(detections)}",
                       (10, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, f"Next Analysis: {max(0, analysis_interval - (current_time - last_analysis_time)):.1f}s",
                       (10, 180), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
            cv2.putText(frame, "Press 'q' to quit",
                       (10, frame.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

            # Show frame
            cv2.imshow("YOLO + AI Analysis", frame)

            # Check for quit
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q') or key == ord('Q'):
                print("Quit requested by user")
                break
            elif key == 27:  # ESC key
                print("ESC key pressed")
                break

        # Cleanup
        cap.release()
        cv2.destroyAllWindows()
        print(" YOLO detection window closed successfully")

    except Exception as e:
        print(f"Error in YOLO detection thread: {e}")
        # Ensure cleanup
        try:
            if 'cap' in locals():
                cap.release()
            cv2.destroyAllWindows()
        except:
            pass

def analyze_image_with_deepseek(image_path: str, prompt: str = "Analyze this image in detail.") -> str:
    """Analyze an image using LLaVA model (DeepSeek requested but using LLaVA)."""
    try:
        import ollama
        import os
        import threading
        import time

        # Check if image file exists
        if not os.path.exists(image_path):
            error_msg = f"Error: Image file not found at {image_path}"
            print(f"Error: {error_msg}")
            return error_msg

        print(f" Analyzing image with LLaVA (DeepSeek fallback): {image_path}")
        print(f" Prompt: {prompt}")

        # Use LLaVA for image analysis with timeout (instead of DeepSeek)
        print(" Sending image to LLaVA model...")

        result = [None]
        error = [None]

        def call_llava():
            try:
                response = ollama.chat(
                    model='llava:7b',  # Using LLaVA instead of deepseek-r1
                    messages=[
                        {
                            'role': 'user',
                            'content': prompt,
                            'images': [image_path]
                        }
                    ]
                )
                result[0] = response['message']['content']
            except Exception as e:
                error[0] = str(e)

        # Run with timeout
        thread = threading.Thread(target=call_llava)
        thread.daemon = True
        thread.start()
        thread.join(timeout=30)  # 30 second timeout

        if thread.is_alive():
            print(" LLaVA analysis timed out")
            return "Error: LLaVA analysis timed out"

        if error[0]:
            print(f"LLaVA error: {error[0]}")
            return f"Error: {error[0]}"

        if result[0]:
            print(f" LLaVA analysis completed (DeepSeek fallback)")
            return result[0]
        else:
            print(" LLaVA returned no result")
            return "Error: No result from LLaVA"

    except Exception as e:
        error_msg = f"LLaVA analysis error (DeepSeek fallback): {e}"
        print(f"Error: {error_msg}")
        return error_msg


# ============================================================================
# LLAVA-ONLY REALTIME VISION FUNCTIONS
# ============================================================================

def start_realtime_vision_with_llava(duration: int = 0, analysis_interval: float = 3.0) -> str:
    """Start real-time vision analysis with continuous camera background - Fast and efficient."""
    try:
        print(" Starting real-time vision analysis...")
        print(f" Analysis interval: {analysis_interval} seconds")
        print(" Text-to-speech: ON")
        print("Press 'q' to quit, 's' to toggle speech, 'i' to change interval")

        # Create camera directory
        camera_dir = ROOT / "camera"
        camera_dir.mkdir(exist_ok=True)

        # Initialize camera
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return "Error: Could not access camera."

        # Set camera properties for better performance
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)

        # Initialize TTS with enhanced voice system
        from tools.voice import get_default_voice_provider
        tts_engine = None
        try:
            provider = get_default_voice_provider()
            tts_engine = "enhanced"  # Mark as using enhanced voice
            print(" Enhanced Text-to-Speech initialized")
        except Exception as e:
            print(f"  Enhanced TTS initialization failed: {e}")
            tts_engine = None

        # Vision settings
        realtime_vision_active = True
        speak_vision = True
        last_analysis = ""
        last_analysis_time = 0
        start_time = time.time()
        frame_count = 0
        current_frame = None
        analyzing = False

        try:
            while realtime_vision_active:
                current_time = time.time()
                elapsed_time = current_time - start_time

                # Break if duration is set and time limit reached
                if duration > 0 and elapsed_time >= duration:
                    break

                # Continuously capture and display frames (background camera)
                ret, frame = cap.read()
                if not ret:
                    break

                frame_count += 1
                current_frame = frame.copy()  # Keep current frame for analysis

                # Display frame with info overlay (always show live feed)
                display_frame = frame.copy()
                cv2.putText(display_frame, f"Real-time Vision - {model_config.ollama_model}",
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.putText(display_frame, f"Interval: {analysis_interval}s | Speech: {'ON' if speak_vision else 'OFF'}",
                           (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

                # Show analysis status
                if analyzing:
                    cv2.putText(display_frame, "ANALYZING...",
                               (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                elif last_analysis:
                    # Show last analysis on screen (truncated)
                    truncated_analysis = last_analysis[:100] + "..." if len(last_analysis) > 100 else last_analysis
                    cv2.putText(display_frame, f"Last: {truncated_analysis}",
                               (10, frame.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)

                cv2.imshow('Real-time Vision Analysis', display_frame)

                # Handle key presses
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('s'):
                    speak_vision = not speak_vision
                    print(f" Speech {'ON' if speak_vision else 'OFF'}")
                elif key == ord('i'):
                    try:
                        new_interval = float(input("Enter new interval (seconds): "))
                        analysis_interval = new_interval
                        print(f" Interval changed to {new_interval} seconds")
                    except:
                        print("Invalid interval")

                # Analyze frame periodically (only when not already analyzing)
                if not analyzing and current_time - last_analysis_time >= analysis_interval:
                    analyzing = True
                    last_analysis_time = current_time

                    # Start analysis in background thread to keep camera rolling
                    import threading
                    def analyze_frame():
                        nonlocal analyzing, last_analysis, current_frame

                        if current_frame is None:
                            analyzing = False
                            return

                        # Save current frame and analyze with LLaVA
                        temp_filename = f"llava_temp_{int(time.time() * 1000)}.jpg"
                        temp_path = camera_dir / temp_filename
                        cv2.imwrite(str(temp_path), current_frame)

                        print(" Analyzing current frame...")

                        # Use streaming analysis for immediate response
                        prompt = "Briefly describe what you see in this image in 1-2 sentences."

                        # Stream the analysis response
                        print("Llama3: ", end="", flush=True)
                        analysis_result = ""

                        # Get image data
                        import base64
                        with open(str(temp_path), 'rb') as f:
                            image_data = base64.b64encode(f.read()).decode()

                        # Stream response from LLaVA
                        try:
                            response = ollama.chat(
                                model=model_config.ollama_vision_model,
                                messages=[
                                    {
                                        "role": "user",
                                        "content": prompt,
                                        "images": [image_data]
                                    }
                                ],
                                stream=True
                            )

                            # Stream response and accumulate text (no voice during streaming)
                            voice_text = ""

                            for chunk in response:
                                if 'message' in chunk and 'content' in chunk['message']:
                                    chunk_text = chunk['message']['content']
                                    print(chunk_text, end="", flush=True)
                                    analysis_result += chunk_text

                                    # Accumulate text for voice (but don't speak yet)
                                    voice_text += chunk_text
                            print()  # New line after streaming

                            # Speak after all text is finished streaming
                            if speak_vision and voice_text:
                                try:
                                    # Use enhanced voice system
                                    from tools.voice import speak_text, get_default_voice_provider
                                    
                                    # Clean up text for speech
                                    clean_text = voice_text.replace('\n', ' ').replace('*', '').replace('_', '')
                                    if len(clean_text) > 200:  # Limit length for real-time speech
                                        clean_text = clean_text[:200] + "..."
                                    
                                    # Use enhanced voice
                                    provider = get_default_voice_provider()
                                    speak_text(clean_text, provider=provider)
                                except Exception as e:
                                    print(f"  TTS error: {e}")

                        except Exception as e:
                            print(f"LLaVA analysis failed: {e}")
                            analysis_result = f"Analysis failed: {e}"

                        if analysis_result and not analysis_result.startswith("Error"):
                            last_analysis = analysis_result
                            print(f"  {analysis_result}")

                        # Clean up temp file
                        try:
                            if os.path.exists(str(temp_path)):
                                os.unlink(str(temp_path))
                        except:
                            pass

                        analyzing = False

                    # Start analysis in background thread
                    analysis_thread = threading.Thread(target=analyze_frame, daemon=True)
                    analysis_thread.start()

        except KeyboardInterrupt:
            pass
        finally:
            realtime_vision_active = False
            cap.release()
            cv2.destroyAllWindows()
            print(" Real-time vision analysis stopped")

        elapsed_time = time.time() - start_time
        return f"LLaVA vision completed. Frames: {frame_count} over {elapsed_time:.1f} seconds."

    except Exception as e:
        return f"Error with LLaVA vision: {e}"

# ============================================================================
# FUNCTION WRAPPERS (for compatibility with other modules)
# ============================================================================

def start_llava_realtime_vision(duration: int = 0, analysis_interval: float = 3.0) -> str:
    """Start LLaVA-only realtime vision analysis."""
    return start_realtime_vision_with_llava(duration, analysis_interval)

def start_interactive_camera_stream_with_llm(duration: int = 0) -> str:
    """Start interactive camera stream where you can input custom prompts for LLM analysis."""
    try:
        # Suppress OpenCV warnings
        import warnings
        warnings.filterwarnings("ignore", category=UserWarning, module="cv2")
        
        print(" Starting Interactive Camera Stream with LLM...")
        print(" You can now input custom prompts for real-time image analysis!")
        print(" Commands:")
        print("  - Type any prompt and press Enter to analyze current frame")
        print("  - Press 'v' and Enter for voice input (speak your prompt)")
        print("  - Type 'cv' for continuous voice mode (keeps listening)")
        print("  - Type 'quit' or 'exit' to stop the camera stream")
        print("  - Type 'help' to see this message again")
        print("  - Press 'q' in camera window to quit")

        # Create camera directory
        camera_dir = ROOT / "camera"
        camera_dir.mkdir(exist_ok=True)

        # Initialize camera with DSHOW backend to avoid MSMF warnings
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            # Fallback to default backend if DSHOW fails
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                return "Error: Could not access camera."

        # Set camera properties for better performance
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer to minimize latency

        # Initialize TTS with enhanced voice system
        from tools.voice import get_default_voice_provider
        tts_engine = None
        try:
            provider = get_default_voice_provider()
            tts_engine = "enhanced"
            print(" Enhanced Text-to-Speech initialized")
        except Exception as e:
            print(f"  Enhanced TTS initialization failed: {e}")
            tts_engine = None

        # Vision settings
        interactive_vision_active = True
        speak_vision = True
        last_analysis = ""
        start_time = time.time()
        frame_count = 0
        current_frame = None
        analyzing = False
        analysis_queue = []  # Queue for pending analysis requests
        continuous_voice = False  # Continuous voice listening mode
        voice_waiting_for_analysis = False  # Track if voice is waiting for analysis completion

        # Start input thread for handling user prompts
        import threading
        import queue
        
        input_queue = queue.Queue()
        
        def input_handler():
            """Handle user input in a separate thread - supports both text and voice."""
            nonlocal continuous_voice, voice_waiting_for_analysis
            
            while interactive_vision_active:
                try:
                    if not continuous_voice:
                        print("\nEnter prompt (or 'quit' to exit):")
                        print("  - Type and press Enter for text input")
                        print("  - Press 'v' and Enter for voice input")
                        print("  - Type 'cv' for continuous voice mode")
                        print("  - Type 'help' for more options")
                        
                        user_input = input("Input: ").strip()
                        
                        if user_input.lower() == 'v':
                            # Single voice input mode
                            print("Listening for voice prompt...")
                            try:
                                from tools.voice import listen_for_speech
                                voice_input = listen_for_speech(timeout=10)
                                if voice_input and "not available" not in voice_input.lower() and "error" not in voice_input.lower() and "timeout" not in voice_input.lower():
                                    print(f"Voice prompt: {voice_input}")
                                    if voice_input.lower() in ['quit', 'exit']:
                                        input_queue.put('QUIT')
                                        break
                                    elif voice_input.lower() == 'help':
                                        print("\n Interactive Camera Stream Commands:")
                                        print("  - Type any prompt and press Enter to analyze current frame")
                                        print("  - Press 'v' and Enter for voice input")
                                        print("  - Type 'cv' for continuous voice mode")
                                        print("  - Type 'quit' or 'exit' to stop the camera stream")
                                        print("  - Type 'help' to see this message again")
                                        print("  - Press 'q' in camera window to quit")
                                        continue
                                    elif voice_input:
                                        input_queue.put(voice_input)
                                else:
                                    print("Voice input failed, please try typing instead")
                            except Exception as e:
                                print(f"Voice input error: {e}")
                                print("Please try typing instead")
                        elif user_input.lower() == 'cv':
                            # Enable continuous voice mode
                            continuous_voice = True
                            print("Continuous voice mode enabled!")
                            print("  - I'll keep listening for voice prompts")
                            print("  - Type 'stop voice' to disable continuous mode")
                            print("  - Type 'quit' to exit completely")
                            continue
                        elif user_input.lower() in ['quit', 'exit']:
                            input_queue.put('QUIT')
                            break
                        elif user_input.lower() == 'help':
                            print("\n Interactive Camera Stream Commands:")
                            print("  - Type any prompt and press Enter to analyze current frame")
                            print("  - Press 'v' and Enter for voice input")
                            print("  - Type 'cv' for continuous voice mode")
                            print("  - Type 'quit' or 'exit' to stop the camera stream")
                            print("  - Type 'help' to see this message again")
                            print("  - Press 'q' in camera window to quit")
                            continue
                        elif user_input:
                            input_queue.put(user_input)
                    else:
                        # Continuous voice mode
                        if not voice_waiting_for_analysis:
                            print("Listening continuously for voice prompts...")
                            print("  (Type 'stop voice' to disable continuous mode)")
                            try:
                                from tools.voice import listen_for_speech
                                voice_input = listen_for_speech(timeout=15)  # Longer timeout for continuous mode
                                if voice_input and "not available" not in voice_input.lower() and "error" not in voice_input.lower() and "timeout" not in voice_input.lower():
                                    print(f"Voice prompt: {voice_input}")
                                    if voice_input.lower() in ['quit', 'exit']:
                                        input_queue.put('QUIT')
                                        break
                                    elif voice_input.lower() in ['stop voice', 'stop continuous', 'disable voice']:
                                        continuous_voice = False
                                        print("Continuous voice mode disabled")
                                        continue
                                    elif voice_input.lower() == 'help':
                                        print("\n Continuous Voice Mode Commands:")
                                        print("  - Just speak your prompts naturally")
                                        print("  - Say 'stop voice' to disable continuous mode")
                                        print("  - Say 'quit' to exit completely")
                                        continue
                                    elif voice_input:
                                        input_queue.put(voice_input)
                                        voice_waiting_for_analysis = True
                                        print("Waiting for analysis to complete before listening again...")
                                else:
                                    print("Voice input failed, continuing to listen...")
                                    time.sleep(1)  # Brief pause before retry
                            except Exception as e:
                                print(f"Voice input error: {e}")
                                print("Continuing to listen...")
                                time.sleep(1)  # Brief pause before retry
                        else:
                            # Waiting for analysis to complete
                            time.sleep(0.5)  # Check every 0.5 seconds
                        
                except (EOFError, KeyboardInterrupt):
                    input_queue.put('QUIT')
                    break

        # Start input thread
        input_thread = threading.Thread(target=input_handler, daemon=True)
        input_thread.start()

        def analyze_frame_with_prompt(frame, prompt):
            """Analyze frame with custom prompt."""
            nonlocal analyzing, last_analysis, voice_waiting_for_analysis
            
            if frame is None:
                return

            analyzing = True
            print(f"\n Analyzing with prompt: '{prompt}'")

            # Save current frame and analyze with LLaVA
            temp_filename = f"interactive_temp_{int(time.time() * 1000)}.jpg"
            temp_path = camera_dir / temp_filename
            cv2.imwrite(str(temp_path), frame)

            # Get image data
            import base64
            with open(str(temp_path), 'rb') as f:
                image_data = base64.b64encode(f.read()).decode()

            # Stream response from LLaVA
            try:
                response = ollama.chat(
                    model=model_config.ollama_vision_model,
                    messages=[
                        {
                            "role": "user",
                            "content": prompt,
                            "images": [image_data]
                        }
                    ],
                    stream=True
                )

                # Stream response and accumulate text
                voice_text = ""
                analysis_result = ""
                print("LLaVA: ", end="", flush=True)

                for chunk in response:
                    if 'message' in chunk and 'content' in chunk['message']:
                        chunk_text = chunk['message']['content']
                        print(chunk_text, end="", flush=True)
                        analysis_result += chunk_text
                        voice_text += chunk_text
                print()  # New line after streaming

                # Speak after all text is finished streaming
                if speak_vision and voice_text:
                    try:
                        from tools.voice import speak_text, get_default_voice_provider
                        
                        # Clean up text for speech
                        clean_text = voice_text.replace('\n', ' ').replace('*', '').replace('_', '')
                        if len(clean_text) > 300:  # Limit length for speech
                            clean_text = clean_text[:300] + "..."
                        
                        # Use enhanced voice
                        provider = get_default_voice_provider()
                        speak_text(clean_text, provider=provider)
                    except Exception as e:
                        print(f"  TTS error: {e}")

                if analysis_result and not analysis_result.startswith("Error"):
                    last_analysis = analysis_result

            except Exception as e:
                print(f"LLaVA analysis failed: {e}")
                analysis_result = f"Analysis failed: {e}"

            # Clean up temp file
            try:
                if os.path.exists(str(temp_path)):
                    os.unlink(str(temp_path))
            except:
                pass

            analyzing = False
            
            # Reset voice waiting flag if in continuous voice mode
            if voice_waiting_for_analysis:
                voice_waiting_for_analysis = False
                print("Analysis complete! Resuming continuous voice listening...")

        try:
            while interactive_vision_active:
                current_time = time.time()
                elapsed_time = current_time - start_time

                # Break if duration is set and time limit reached
                if duration > 0 and elapsed_time >= duration:
                    break

                # Check for user input
                try:
                    user_prompt = input_queue.get_nowait()
                    if user_prompt == 'QUIT':
                        break
                    elif user_prompt and current_frame is not None:
                        # Start analysis in background thread
                        analysis_thread = threading.Thread(
                            target=analyze_frame_with_prompt, 
                            args=(current_frame.copy(), user_prompt),
                            daemon=True
                        )
                        analysis_thread.start()
                except queue.Empty:
                    pass

                # Continuously capture and display frames
                ret, frame = cap.read()
                if not ret:
                    # Try to reinitialize camera if frame reading fails
                    print(" Camera frame read failed, attempting to reinitialize...")
                    cap.release()
                    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
                    if not cap.isOpened():
                        cap = cv2.VideoCapture(0)
                    if not cap.isOpened():
                        print(" Camera reinitialization failed, stopping stream")
                        break
                    continue

                frame_count += 1
                current_frame = frame.copy()

                # Display frame with info overlay
                display_frame = frame.copy()
                cv2.putText(display_frame, f"Interactive Camera Stream - {model_config.ollama_model}",
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                voice_status = "WAITING" if voice_waiting_for_analysis else ("CONTINUOUS" if continuous_voice else "MANUAL")
                cv2.putText(display_frame, f"Speech: {'ON' if speak_vision else 'OFF'} | Voice: {voice_status} | Frames: {frame_count}",
                           (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                cv2.putText(display_frame, "Press 'v' for voice input | 's' to toggle speech | 'q' to quit",
                           (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)

                # Show analysis status
                if analyzing:
                    cv2.putText(display_frame, "ANALYZING...",
                               (10, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                elif last_analysis:
                    # Show last analysis on screen (truncated)
                    truncated_analysis = last_analysis[:80] + "..." if len(last_analysis) > 80 else last_analysis
                    cv2.putText(display_frame, f"Last: {truncated_analysis}",
                               (10, frame.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)

                cv2.putText(display_frame, "Type prompts or press 'v' for voice",
                           (10, frame.shape[0] - 50), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 0), 1)

                cv2.imshow('Interactive Camera Stream', display_frame)

                # Handle key presses
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('s'):
                    speak_vision = not speak_vision
                    print(f" Speech {'ON' if speak_vision else 'OFF'}")
                elif key == ord('v'):
                    # Voice input from camera window
                    print("Voice input triggered from camera window...")
                    try:
                        from tools.voice import listen_for_speech
                        voice_input = listen_for_speech(timeout=10)
                        if voice_input and "not available" not in voice_input.lower() and "error" not in voice_input.lower() and "timeout" not in voice_input.lower():
                            print(f"🎤 Voice prompt: {voice_input}")
                            if voice_input.lower() not in ['quit', 'exit', 'help'] and voice_input:
                                # Start analysis in background thread
                                analysis_thread = threading.Thread(
                                    target=analyze_frame_with_prompt, 
                                    args=(current_frame.copy(), voice_input),
                                    daemon=True
                                )
                                analysis_thread.start()
                        else:
                            print("Voice input failed")
                    except Exception as e:
                        print(f"❌ Voice input error: {e}")

        except KeyboardInterrupt:
            pass
        finally:
            interactive_vision_active = False
            cap.release()
            cv2.destroyAllWindows()
            print(" Interactive camera stream stopped")

        elapsed_time = time.time() - start_time
        return f"Interactive camera stream completed. Frames: {frame_count} over {elapsed_time:.1f} seconds."

    except Exception as e:
        return f"Error with interactive camera stream: {e}"

def start_camera_stream_with_model_selection() -> str:
    """Start camera stream with model selection."""
    return start_camera_stream()

def start_interactive_camera_stream() -> str:
    """Start interactive camera stream with custom prompt input."""
    return start_interactive_camera_stream_with_llm()

def start_realtime_camera_stream(duration: int = 0, analysis_interval: int = 10, use_deepseek: bool = False) -> str:
    """Start realtime camera stream."""
    return start_camera_stream(duration, analysis_interval, use_deepseek)

def start_realtime_object_recognition(confidence_threshold: float = 0.5, analysis_prompt: str = "Analyze the detected objects and scene context.") -> str:
    """Start realtime object recognition."""
    return start_yolo_detection_window(confidence_threshold)

def start_yolo_camera_stream(duration: int = 0, confidence_threshold: float = 0.5, analysis_interval: int = 1) -> str:
    """Start real-time camera stream with YOLO object detection."""
    from tools.camera import start_yolo_camera_stream as camera_yolo_stream
    return camera_yolo_stream(duration, confidence_threshold, analysis_interval)

def research_google_iterative(query: str, target_keyword: str = None, max_steps: int = 5, use_snapshots: bool = True, write_result: bool = True, result_filename: str = "result.md") -> str:
    """Research Google iteratively."""
    from utils.research import research_google_iterative as _research_google_iterative
    return _research_google_iterative(query, target_keyword, max_steps, use_snapshots, write_result, result_filename)

def diagnose_voice_system() -> str:
    """Diagnose voice system."""
    from tools.voice import diagnose_voice_system as _diagnose_voice_system
    return _diagnose_voice_system()

# File operations
def read_file_operation(file_path: str) -> str:
    """Read a text file and return its contents."""
    try:
        print(f"Reading file: {file_path}")
        result = read_file(file_path)
        # Don't print additional success message since read_file already returns the content
        return result
    except Exception as e:
        error_msg = f"Error reading file: {e}"
        print(error_msg)
        return error_msg

def write_file_operation(file_path: str, content: str) -> str:
    """Write content to a text file."""
    try:
        print(f"Writing file: {file_path}")
        result = write_file(file_path, content)
        # Don't print additional success message since write_file already returns success message
        return result
    except Exception as e:
        error_msg = f"Error writing file: {e}"
        print(error_msg)
        return error_msg

# Unused function stubs removed for cleaner code

# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

def main():
    """Main interactive chat interface."""
    import sys
    from agents.chat_agent import ChatAgent

    # Check for debug flag
    debug_mode = '--debug' in sys.argv

    try:
        agent = ChatAgent()
        print(" Agentic AI Chat")
        print("=" * 50)

        # Skip automatic camera stream to avoid conflicts
        print("\n Camera ready - say 'start camera stream' to begin analysis")

        # Connect to Mochi network on startup
        try:
            from config import ENABLE_WIFI_AUTO_SWITCH
            if ENABLE_WIFI_AUTO_SWITCH:
                from utils.wifi_manager import connect_to_mochi_on_startup
                connect_to_mochi_on_startup()
        except Exception as e:
            print(f"⚠️  WiFi auto-connect skipped: {e}")

        # Initialize Ollama
        print("\nInitializing Ollama...")
        result = agent.switch_to_ollama()
        if "Error" in result or "Cannot use" in result:
            print(f"ERROR: {result}")
            print("Please make sure Ollama is installed and running.")
            print("You can install it from: https://ollama.ai/")
            print("Then run: ollama serve")
            return
        else:
            print(f" {result}")

        # Initialize web hosting (optional)
        web_hosting_enabled = False
        try:
            from web_hosting.web_server import start_web_hosting, get_web_hosting_server
            from web_hosting.integration import initialize_ai_web_integration
            from web_hosting.web_controller import initialize_web_controller
            
            print("\nStarting Web Hosting Server...")
            web_server = start_web_hosting(host='0.0.0.0', web_port=3000, ws_port=8765, debug_mode=debug_mode)
            initialize_ai_web_integration()
            
            # Initialize web controller with AI agent
            initialize_web_controller(web_server, agent)
            
            # Camera stream will be started manually when needed via web interface
            web_hosting_enabled = True
            
            print("Web hosting server started with full control")
            print("   Web UI: http://0.0.0.0:3000")
            print("   WebSocket: ws://0.0.0.0:8765")
            print("   Full system control available from web interface")
            # Get current IP address dynamically
            try:
                from utils.network import format_web_url
                web_url = format_web_url(3000)
                print(f"   Other devices can access via {web_url}")
            except ImportError:
                print("   Other devices can access via http://YOUR_IP:3000")
            
        except ImportError:
            print("Web hosting not available (install flask and websockets)")
        except Exception as e:
            print(f"Web hosting failed to start: {e}")

        print("\nType /help for commands, or just start chatting!")
        if web_hosting_enabled:
            print("Web UI available on other devices")
        print("=" * 50)

        while True:
            try:
                # Get user input - voice or text based on mode
                if agent.voice_mode and agent.voice_available:
                    print("\n[VOICE] Listening for voice input...")
                    user_input = agent.get_voice_input("Please speak your request:")

                    # Check if voice mode was disabled by voice command
                    if user_input == "VOICE_MODE_DISABLED":
                        # Voice mode was disabled by voice command, continue to next iteration
                        continue

                    # Check if voice input was successful
                    if (user_input and
                        user_input != "Voice functionality not available." and
                        "No speech detected" not in user_input and
                        "Could not understand" not in user_input and
                        "Speech recognition service error" not in user_input and
                        "Speech recognition failed" not in user_input and
                        "Microphone error" not in user_input and
                        "Error with speech-to-text" not in user_input):
                        print(f"\nYou (voice): {user_input}")
                    else:
                        # Voice input failed, but get_voice_input already handled the fallback
                        print(f"Voice input issue: {user_input}")
                        # user_input already contains the fallback input from get_voice_input
                else:
                    user_input = input("\nYou: ").strip()

                if not user_input:
                    continue

                # Handle commands
                if user_input.startswith("/"):
                    if user_input == "/exit":
                        print("Goodbye!")
                        break
                    elif user_input == "/help":
                        agent.show_help()
                        continue
                    elif user_input == "/tools":
                        agent.show_tools()
                        continue
                    elif user_input == "/clear":
                        agent.clear_history()
                        continue
                    elif user_input == "/voice":
                        agent.toggle_voice_mode()
                        continue
                    elif user_input == "/voice-diagnose":
                        print(" Diagnosing voice system...")
                        result = diagnose_voice_system()
                        print(result)
                        continue
                    elif user_input == "/whisper-model":
                        from tools.voice import get_whisper_model_info
                        print(f"Current Whisper model: {get_whisper_model_info()}")
                        continue
                    elif user_input.startswith("/whisper-model "):
                        model_name = user_input.split(" ", 1)[1].strip()
                        from tools.voice import set_whisper_model
                        result = set_whisper_model(model_name)
                        print(result)
                        continue
                    elif user_input == "/voices":
                        from tools.voice import list_available_voices
                        result = list_available_voices()
                        print(result)
                        continue
                    elif user_input.startswith("/voice-set "):
                        parts = user_input.split(" ", 2)
                        if len(parts) >= 2:
                            try:
                                voice_id = int(parts[1])
                                rate = int(parts[2]) if len(parts) > 2 else 200
                                from tools.voice import set_voice_preferences
                                result = set_voice_preferences(voice_id, rate)
                                print(result)
                            except ValueError:
                                print("Invalid voice ID or rate. Use: /voice-set <voice_id> [rate]")
                        else:
                            print("Usage: /voice-set <voice_id> [rate]")
                        continue
                    elif user_input == "/voice-providers":
                        from tools.enhanced_voice import list_available_voices_enhanced
                        voices = list_available_voices_enhanced()
                        for provider, voice_list in voices.items():
                            print(f"\n{provider.upper()}:")
                            if isinstance(voice_list, list):
                                for voice in voice_list[:5]:
                                    print(f"  - {voice}")
                            else:
                                print(f"  {voice_list}")
                        continue
                    elif user_input.startswith("/voice-provider "):
                        provider = user_input.split(" ", 1)[1].strip()
                        from tools.voice import set_default_voice_provider
                        result = set_default_voice_provider(provider)
                        print(result)
                        continue
                    elif user_input == "/voice-provider":
                        from tools.voice import get_default_voice_provider
                        provider = get_default_voice_provider()
                        print(f"Current voice provider: {provider}")
                        continue
                    elif user_input == "/voice-test":
                        from tools.enhanced_voice import test_all_voices
                        test_all_voices()
                        continue
                    elif user_input == "/voice-install":
                        from tools.enhanced_voice import install_voice_dependencies
                        install_voice_dependencies()
                        continue
                    elif user_input == "/model":
                        status = agent.get_model_status()
                        print(f"Current Text Model: {status['current_provider'].upper()} ({status.get('ollama_model', 'unknown')})")
                        print(f"Vision Model: LLaVA ({status.get('ollama_vision_model', 'llava:7b')})")
                        print(f"Ollama Available: {len(status.get('ollama_models', [])) > 0}")
                        if status.get('ollama_models'):
                            print(f"Ollama Models: {', '.join(status['ollama_models'])}")
                        continue
                    elif user_input == "/route":
                        print("Usage: /route general | web | medical | clear")
                        continue
                    elif user_input.startswith("/route "):
                        route_arg = user_input.split(" ", 1)[1].strip()
                        if route_arg.lower() in ("clear", "none", "off"):
                            print(agent.set_route_override(None))
                        else:
                            print(agent.set_route_override(route_arg))
                        continue
                    elif user_input == "/workflow":
                        agent.show_workflow_status()
                        continue
                    elif user_input == "/memory":
                        agent.get_memory_stats()
                        continue
                    elif user_input == "/conversations":
                        agent.list_conversations()
                        continue
                    elif user_input.startswith("/switch "):
                        thread_id = user_input[8:].strip()
                        agent.switch_conversation(thread_id)
                        continue
                    elif user_input == "/fresh":
                        agent.start_fresh_conversation()
                        continue
                    elif user_input == "/debug-memory":
                        agent.debug_memory_context()
                        continue
                    elif user_input == "/preferences":
                        prefs = agent.get_preferences()
                        print("📝 Current Preferences:")
                        for key, value in prefs.items():
                            print(f"   {key}: {value}")
                        continue
                    elif user_input == "/save-prefs":
                        # Save current preferences
                        current_prefs = {
                            'voice_mode': agent.voice_mode,
                            'voice_provider': 'edge',
                            'voice_rate': 200,
                            'preferred_model': 'llama3'
                        }
                        agent.save_preferences(current_prefs)
                        continue
                    elif user_input == "/main":
                        agent._auto_switch_to_main_thread()
                        continue
                    else:
                        print("Unknown command. Type /help for available commands.")
                        continue

                # Process user input with streaming voice (if voice mode enabled)
                if agent.voice_mode and agent.voice_available:
                    # Use streaming with immediate voice
                    print("\n Assistant: ", end="", flush=True)
                    response = agent.process_user_input(user_input)
                    # Response is already streamed and printed, just add newline
                    print()  # New line after streaming
                else:
                    # Use regular processing without voice
                    print("\n Assistant: ", end="", flush=True)
                    response = agent.process_user_input(user_input)
                    # Response is already streamed and printed, just add newline
                    print()  # New line after streaming response
                    
                    # Broadcast to web clients if hosting is enabled
                    if web_hosting_enabled and response:
                        try:
                            from web_hosting.integration import broadcast_to_web_clients
                            broadcast_to_web_clients(response)
                        except:
                            pass  # Ignore broadcast errors

            except KeyboardInterrupt:
                print("\n\nGoodbye!")
                break
            except EOFError:
                print("\n\nGoodbye!")
                break

    except SystemExit as e:
        print(f"Error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()