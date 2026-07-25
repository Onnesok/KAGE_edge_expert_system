#!/usr/bin/env python3
"""
Real-time Object Recognition and Analysis System
===============================================

This module provides continuous camera monitoring with:
- Real-time YOLO object detection
- LLaVA vision analysis
- Object tracking and change detection
- Voice announcements for new objects
- Performance monitoring
"""

import cv2
import time
import threading
import queue
from pathlib import Path
from typing import Dict, List, Set, Optional, Callable
from datetime import datetime
import json

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False

try:
    import ollama
    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False

ROOT = Path(__file__).resolve().parents[1]


class RealTimeObjectRecognizer:
    """Real-time object recognition and analysis system."""
    
    def __init__(self, 
                 confidence_threshold: float = 0.5,
                 analysis_interval: float = 3.0,
                 max_history: int = 100):
        """Initialize the real-time recognizer."""
        self.confidence_threshold = confidence_threshold
        self.analysis_interval = analysis_interval
        self.max_history = max_history
        
        # State management
        self.is_running = False
        self.current_objects: Set[str] = set()
        self.previous_objects: Set[str] = set()
        self.object_history: List[Dict] = []
        self.analysis_results: List[Dict] = []
        
        # Performance tracking
        self.frame_count = 0
        self.detection_times: List[float] = []
        self.analysis_times: List[float] = []
        
        # Threading
        self.camera_thread: Optional[threading.Thread] = None
        self.analysis_thread: Optional[threading.Thread] = None
        self.frame_queue = queue.Queue(maxsize=5)
        self.stop_event = threading.Event()
        
        # Callbacks
        self.on_new_objects: Optional[Callable] = None
        self.on_analysis_complete: Optional[Callable] = None
        
        # Initialize models
        self.yolo_model = None
        self.camera = None
        self._initialize_models()
    
    def _initialize_models(self):
        """Initialize YOLO model and camera."""
        if not YOLO_AVAILABLE:
            print("Error: YOLO not available. Install with: pip install ultralytics")
            return
        
        try:
            print("Initializing Initializing YOLO model...")
            self.yolo_model = YOLO('yolov8n.pt')
            print("Success: YOLO model loaded successfully")
        except Exception as e:
            print(f"Error: Failed to load YOLO model: {e}")
        
        try:
            print("Camera: Initializing camera...")
            self.camera = cv2.VideoCapture(0)
            if not self.camera.isOpened():
                print("Error: Could not open camera")
                return
            
            # Set camera properties for better performance
            self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.camera.set(cv2.CAP_PROP_FPS, 30)
            print("Success: Camera initialized successfully")
        except Exception as e:
            print(f"Error: Failed to initialize camera: {e}")
    
    def set_callbacks(self, 
                     on_new_objects: Optional[Callable] = None,
                     on_analysis_complete: Optional[Callable] = None):
        """Set callback functions for events."""
        self.on_new_objects = on_new_objects
        self.on_analysis_complete = on_analysis_complete
    
    def _capture_frames(self):
        """Capture frames continuously in a separate thread."""
        print("Frame: Starting frame capture...")
        
        while not self.stop_event.is_set() and self.camera and self.camera.isOpened():
            start_time = time.time()
            
            ret, frame = self.camera.read()
            if not ret:
                print("Warning: Failed to capture frame")
                continue
            
            # Add frame to queue for processing
            try:
                self.frame_queue.put_nowait({
                    'frame': frame,
                    'timestamp': time.time(),
                    'frame_id': self.frame_count
                })
                self.frame_count += 1
            except queue.Full:
                # Remove old frame and add new one
                try:
                    self.frame_queue.get_nowait()
                    self.frame_queue.put_nowait({
                        'frame': frame,
                        'timestamp': time.time(),
                        'frame_id': self.frame_count
                    })
                    self.frame_count += 1
                except queue.Empty:
                    pass
            
            # Control frame rate
            elapsed = time.time() - start_time
            target_time = 1.0 / 10.0  # 10 FPS for detection
            if elapsed < target_time:
                time.sleep(target_time - elapsed)
        
        print("Frame: Frame capture stopped")
    
    def _process_frames(self):
        """Process frames for object detection and analysis."""
        print("Processing: Starting frame processing...")
        last_analysis_time = 0
        
        while not self.stop_event.is_set():
            try:
                # Get frame from queue
                frame_data = self.frame_queue.get(timeout=1.0)
                frame = frame_data['frame']
                timestamp = frame_data['timestamp']
                frame_id = frame_data['frame_id']
                
                # Run YOLO detection
                detection_start = time.time()
                detected_objects = self._detect_objects(frame)
                detection_time = time.time() - detection_start
                
                self.detection_times.append(detection_time)
                if len(self.detection_times) > 100:
                    self.detection_times.pop(0)
                
                # Update object tracking
                self._update_object_tracking(detected_objects, timestamp)
                
                # Run analysis if interval has passed
                current_time = time.time()
                if (current_time - last_analysis_time) >= self.analysis_interval:
                    last_analysis_time = current_time
                    
                    if detected_objects:
                        analysis_start = time.time()
                        analysis_result = self._analyze_objects(frame, detected_objects)
                        analysis_time = time.time() - analysis_start
                        
                        self.analysis_times.append(analysis_time)
                        if len(self.analysis_times) > 50:
                            self.analysis_times.pop(0)
                        
                        # Store analysis result
                        self.analysis_results.append({
                            'timestamp': timestamp,
                            'frame_id': frame_id,
                            'objects': list(detected_objects),
                            'analysis': analysis_result,
                            'detection_time': detection_time,
                            'analysis_time': analysis_time
                        })
                        
                        if len(self.analysis_results) > self.max_history:
                            self.analysis_results.pop(0)
                        
                        # Trigger callback
                        if self.on_analysis_complete:
                            try:
                                self.on_analysis_complete({
                                    'objects': list(detected_objects),
                                    'analysis': analysis_result,
                                    'timestamp': timestamp
                                })
                            except Exception as e:
                                print(f"Warning: Analysis callback error: {e}")
                
                self.frame_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                print(f"Warning: Frame processing error: {e}")
        
        print("Processing: Frame processing stopped")
    
    def _detect_objects(self, frame) -> Set[str]:
        """Detect objects in frame using YOLO."""
        if not self.yolo_model:
            return set()
        
        try:
            results = self.yolo_model(frame, verbose=False)
            detected_objects = set()
            
            # Process results - ultralytics returns a list
            for result in results:
                if hasattr(result, 'boxes') and result.boxes is not None:
                    boxes = result.boxes
                    for i in range(len(boxes)):
                        confidence = boxes.conf[i].item() if hasattr(boxes, 'conf') else 0.0
                        if confidence >= self.confidence_threshold:
                            class_id = int(boxes.cls[i].item()) if hasattr(boxes, 'cls') else -1
                            class_name = result.names.get(class_id, f"class_{class_id}")
                            detected_objects.add(class_name)
            
            return detected_objects
            
        except Exception as e:
            print(f"Warning: YOLO detection error: {e}")
            return set()
    
    def _update_object_tracking(self, detected_objects: Set[str], timestamp: float):
        """Update object tracking and detect new objects."""
        self.previous_objects = self.current_objects.copy()
        self.current_objects = detected_objects.copy()
        
        # Find new objects
        new_objects = detected_objects - self.previous_objects
        if new_objects:
            print(f"New New objects detected: {', '.join(new_objects)}")
            
            # Store in history
            self.object_history.append({
                'timestamp': timestamp,
                'new_objects': list(new_objects),
                'all_objects': list(detected_objects)
            })
            
            if len(self.object_history) > self.max_history:
                self.object_history.pop(0)
            
            # Trigger callback
            if self.on_new_objects:
                try:
                    self.on_new_objects(list(new_objects), list(detected_objects))
                except Exception as e:
                    print(f"Warning: New objects callback error: {e}")
    
    def _analyze_objects(self, frame, detected_objects: Set[str]) -> str:
        """Analyze detected objects using LLaVA."""
        if not OLLAMA_AVAILABLE:
            return "Ollama not available for analysis"
        
        try:
            # Save frame for analysis
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
            frame_path = f"camera/realtime_analysis_{timestamp}.jpg"
            
            # Ensure camera directory exists
            camera_dir = ROOT / "camera"
            camera_dir.mkdir(exist_ok=True)
            
            cv2.imwrite(str(camera_dir / frame_path), frame)
            
            # Create analysis prompt
            objects_str = ', '.join(detected_objects)
            prompt = f"""Analyze this image and describe what you see, focusing on these detected objects: {objects_str}

Please provide:
1. A brief description of the scene
2. Details about the detected objects
3. Any interesting interactions or context
4. Overall scene assessment

Keep the response concise but informative."""
            
            # Call LLaVA via Ollama
            response = ollama.chat(
                model='llava:7b',
                messages=[{
                    "role": "user",
                    "content": prompt,
                    "images": [self._encode_image(str(camera_dir / frame_path))]
                }],
                stream=False,
                options={
                    'temperature': 0.7,
                    'top_p': 0.9,
                    'num_ctx': 2048
                }
            )
            
            analysis = response['message']['content']
            
            # Clean up temporary file
            try:
                (camera_dir / frame_path).unlink()
            except:
                pass
            
            return analysis
            
        except Exception as e:
            return f"Analysis error: {e}"
    
    def _encode_image(self, image_path: str) -> str:
        """Encode image to base64 for Ollama."""
        import base64
        with open(image_path, 'rb') as img_file:
            return base64.b64encode(img_file.read()).decode('utf-8')
    
    def start(self):
        """Start real-time recognition."""
        if not self.yolo_model or not self.camera:
            return "Error: Models not initialized properly"
        
        if self.is_running:
            return "Warning: Recognition already running"
        
        print("Starting Starting real-time object recognition...")
        self.is_running = True
        self.stop_event.clear()
        
        # Start threads
        self.camera_thread = threading.Thread(target=self._capture_frames, daemon=True)
        self.analysis_thread = threading.Thread(target=self._process_frames, daemon=True)
        
        self.camera_thread.start()
        self.analysis_thread.start()
        
        return "Success: Real-time recognition started successfully"
    
    def stop(self):
        """Stop real-time recognition."""
        if not self.is_running:
            return "Warning: Recognition not running"
        
        print("Stopping Stopping real-time recognition...")
        self.is_running = False
        self.stop_event.set()
        
        # Wait for threads to finish
        if self.camera_thread and self.camera_thread.is_alive():
            self.camera_thread.join(timeout=2)
        
        if self.analysis_thread and self.analysis_thread.is_alive():
            self.analysis_thread.join(timeout=2)
        
        # Clean up camera
        if self.camera:
            self.camera.release()
        
        print("Success: Real-time recognition stopped")
        return "Real-time recognition stopped successfully"
    
    def get_status(self) -> Dict:
        """Get current status and statistics."""
        avg_detection_time = sum(self.detection_times) / len(self.detection_times) if self.detection_times else 0
        avg_analysis_time = sum(self.analysis_times) / len(self.analysis_times) if self.analysis_times else 0
        
        return {
            'is_running': self.is_running,
            'frame_count': self.frame_count,
            'current_objects': list(self.current_objects),
            'new_objects_count': len(self.object_history),
            'analysis_count': len(self.analysis_results),
            'avg_detection_time_ms': round(avg_detection_time * 1000, 2),
            'avg_analysis_time_ms': round(avg_analysis_time * 1000, 2),
            'confidence_threshold': self.confidence_threshold,
            'analysis_interval': self.analysis_interval
        }
    
    def get_recent_analysis(self, count: int = 5) -> List[Dict]:
        """Get recent analysis results."""
        return self.analysis_results[-count:] if self.analysis_results else []
    
    def get_object_history(self, count: int = 10) -> List[Dict]:
        """Get recent object detection history."""
        return self.object_history[-count:] if self.object_history else []


# Global instance
_realtime_recognizer: Optional[RealTimeObjectRecognizer] = None


def start_realtime_recognition(confidence_threshold: float = 0.5, 
                              analysis_interval: float = 3.0) -> str:
    """Start global real-time recognition system."""
    global _realtime_recognizer
    
    if _realtime_recognizer and _realtime_recognizer.is_running:
        return "Warning: Real-time recognition already running"
    
    _realtime_recognizer = RealTimeObjectRecognizer(
        confidence_threshold=confidence_threshold,
        analysis_interval=analysis_interval
    )
    
    # Set up callbacks for voice announcements
    def on_new_objects(new_objects: List[str], all_objects: List[str]):
        if new_objects:
            announcement = f"New objects detected: {', '.join(new_objects)}"
            print(f"Voice: {announcement}")
            # You can add voice synthesis here if needed
    
    def on_analysis_complete(data: Dict):
        objects = data['objects']
        analysis = data['analysis']
        print(f"Analysis: Analysis for {', '.join(objects)}: {analysis[:100]}...")
    
    _realtime_recognizer.set_callbacks(
        on_new_objects=on_new_objects,
        on_analysis_complete=on_analysis_complete
    )
    
    return _realtime_recognizer.start()


def stop_realtime_recognition() -> str:
    """Stop global real-time recognition system."""
    global _realtime_recognizer
    
    if not _realtime_recognizer:
        return "Warning: Real-time recognition not initialized"
    
    return _realtime_recognizer.stop()


def get_realtime_status() -> Dict:
    """Get status of real-time recognition system."""
    global _realtime_recognizer
    
    if not _realtime_recognizer:
        return {'is_running': False, 'error': 'Not initialized'}
    
    return _realtime_recognizer.get_status()


def get_realtime_analysis(count: int = 5) -> List[Dict]:
    """Get recent analysis results."""
    global _realtime_recognizer
    
    if not _realtime_recognizer:
        return []
    
    return _realtime_recognizer.get_recent_analysis(count)
