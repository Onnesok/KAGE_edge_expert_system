"""
Real-time Continuous Camera Workflow with YOLO
==============================================

This module implements a continuous camera monitoring system that:
1. Captures video frames continuously
2. Runs YOLO object detection on each frame
3. Analyzes detected objects with LLaVA
4. Provides real-time feedback and alerts
5. Runs indefinitely until stopped
"""

from typing import Dict, Any, List, Optional
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel, Field
import cv2
import time
import threading
from datetime import datetime

from .agent_state import AgentState
from tools.yolo import detect_objects_yolo
from tools.ollama import analyze_image_with_ollama
from tools.voice import speak_text_async
from config import ModelConfig


class RealtimeCameraState(BaseModel):
    """State for real-time camera monitoring."""
    is_running: bool = False
    confidence_threshold: float = 0.5
    analysis_interval: float = 2.0  # seconds between analyses
    frame_count: int = 0
    last_analysis_time: float = 0
    detected_objects_history: List[str] = Field(default_factory=list)
    current_objects: List[str] = Field(default_factory=list)
    new_objects: List[str] = Field(default_factory=list)
    analysis_results: List[str] = Field(default_factory=list)
    
    # Workflow control
    status: str = "initialized"
    error: Optional[str] = None
    frame_path: Optional[str] = None


def initialize_camera_node(state: RealtimeCameraState) -> Dict[str, Any]:
    """Initialize the camera for real-time monitoring."""
    try:
        print("Camera: Initializing real-time camera monitoring...")
        
        # Initialize camera
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return {"error": "Could not open camera"}
        
        # Set camera properties
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        
        print("Success: Camera initialized successfully")
        print(f"Info: Resolution: 640x480, FPS: 30")
        print(f"Target: Confidence threshold: {state.confidence_threshold}")
        print(f"Timing: Analysis interval: {state.analysis_interval} seconds")
        
        return {
            "status": "camera_initialized",
            "is_running": True
        }
        
    except Exception as e:
        return {"error": f"Camera initialization failed: {str(e)}"}


def capture_frame_node(state: RealtimeCameraState) -> Dict[str, Any]:
    """Capture a frame from the camera."""
    try:
        print(f"Frame: Capturing frame {state.frame_count + 1}...")
        
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return {"error": "Camera not available"}
        
        # Give camera time to initialize
        time.sleep(0.1)
        
        ret, frame = cap.read()
        cap.release()
        
        if not ret or frame is None:
            return {"error": "Failed to capture frame - camera may be busy"}
        
        print(f"Success: Frame captured successfully")
        
        # Save frame for analysis
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        frame_path = f"camera/realtime_frame_{timestamp}.jpg"
        
        # Ensure camera directory exists
        import os
        os.makedirs("camera", exist_ok=True)
        
        success = cv2.imwrite(frame_path, frame)
        if not success:
            return {"error": "Failed to save frame to disk"}
        
        print(f"Saved: Frame saved to: {frame_path}")
        
        return {
            "frame_path": frame_path,
            "frame_count": state.frame_count + 1,
            "status": "frame_captured"
        }
        
    except Exception as e:
        return {"error": f"Frame capture failed: {str(e)}"}


def yolo_detection_node(state: RealtimeCameraState) -> Dict[str, Any]:
    """Run YOLO detection on the captured frame."""
    try:
        if not hasattr(state, 'frame_path') or not state.frame_path:
            print("Error: No frame_path in state - frame capture may have failed")
            return {"error": "No frame to analyze"}
        
        # Check if frame file actually exists
        import os
        if not os.path.exists(state.frame_path):
            print(f"Error: Frame file not found: {state.frame_path}")
            return {"error": f"Frame file not found: {state.frame_path}"}
        
        print(f"Detection: Running YOLO detection on frame {state.frame_count}...")
        print(f"File: Frame path: {state.frame_path}")
        
        # Run YOLO detection
        yolo_result = detect_objects_yolo(
            state.frame_path,
            state.confidence_threshold,
            None  # No analysis function for YOLO-only detection
        )
        
        # Parse detected objects
        detected_objects = []
        if "No objects detected" not in yolo_result:
            lines = yolo_result.split('\n')
            for line in lines:
                if ':' in line and not line.startswith('Error'):
                    obj_name = line.split(':')[0].strip()
                    if obj_name and obj_name not in detected_objects:
                        detected_objects.append(obj_name)
        
        # Check for new objects
        new_objects = []
        for obj in detected_objects:
            if obj not in state.current_objects:
                new_objects.append(obj)
        
        print(f"Info: Detected objects: {detected_objects}")
        if new_objects:
            print(f"New: New objects: {new_objects}")
        
        return {
            "current_objects": detected_objects,
            "new_objects": new_objects,
            "detected_objects_history": state.detected_objects_history + detected_objects,
            "status": "objects_detected"
        }
        
    except Exception as e:
        return {"error": f"YOLO detection failed: {str(e)}"}


def llava_analysis_node(state: RealtimeCameraState) -> Dict[str, Any]:
    """Run LLaVA analysis on the frame with detected objects."""
    try:
        if not hasattr(state, 'frame_path') or not state.frame_path:
            return {"error": "No frame to analyze"}
        
        print("Analysis: Running LLaVA vision analysis...")
        
        # Create analysis prompt
        if state.current_objects:
            prompt = f"Detected objects: {', '.join(state.current_objects)}\n\nAnalyze this scene and describe what you see in detail. Focus on the detected objects and their context."
        else:
            prompt = "No objects detected by YOLO. Analyze this scene and describe what you see in detail."
        
        # Run LLaVA analysis
        model_config = ModelConfig()
        analysis_result = analyze_image_with_ollama(
            state.frame_path,
            prompt,
            model_config
        )
        
        print(f"Success: LLaVA analysis complete: {analysis_result[:100]}...")
        
        return {
            "analysis_results": state.analysis_results + [analysis_result],
            "status": "analysis_complete"
        }
        
    except Exception as e:
        return {"error": f"LLaVA analysis failed: {str(e)}"}


def voice_announcement_node(state: RealtimeCameraState) -> Dict[str, Any]:
    """Announce new objects or important findings via voice."""
    try:
        if state.new_objects:
            announcement = f"New objects detected: {', '.join(state.new_objects)}"
            print(f"Voice: Announcing: {announcement}")
            from tools.voice import get_default_voice_provider
            provider = get_default_voice_provider()
            speak_text_async(announcement, provider=provider)
        
        return {
            "status": "announced"
        }
        
    except Exception as e:
        print(f"Voice announcement failed: {e}")
        return {
            "status": "announcement_failed"
        }


def should_continue_realtime(state: RealtimeCameraState) -> str:
    """Determine the next step in the real-time workflow."""
    if state.error:
        return "error"
    elif not state.is_running:
        return "end"
    elif state.status == "initialized":
        return "initialize_camera"
    elif state.status == "camera_initialized":
        return "capture_frame"
    elif state.status == "frame_captured":
        return "yolo_detection"
    elif state.status == "objects_detected":
        return "llava_analysis"
    elif state.status == "analysis_complete":
        return "voice_announcement"
    elif state.status in ["announced", "announcement_failed"]:
        # Check if enough time has passed for next analysis
        current_time = time.time()
        if current_time - state.last_analysis_time >= state.analysis_interval:
            return "capture_frame"
        else:
            return "wait"
    else:
        return "end"


def wait_node(state: RealtimeCameraState) -> Dict[str, Any]:
    """Wait for the next analysis cycle."""
    try:
        current_time = time.time()
        time_since_last = current_time - state.last_analysis_time
        wait_time = state.analysis_interval - time_since_last
        
        if wait_time > 0:
            print(f"Waiting: Waiting {wait_time:.1f} seconds until next analysis...")
            time.sleep(wait_time)
        
        return {
            "last_analysis_time": time.time(),
            "status": "ready_for_next"
        }
        
    except Exception as e:
        return {"error": f"Wait failed: {str(e)}"}


def error_handler_realtime(state: RealtimeCameraState) -> Dict[str, Any]:
    """Handle errors in the real-time workflow."""
    return {
        "status": "error",
        "is_running": False
    }


def create_realtime_camera_workflow() -> StateGraph:
    """Create the real-time camera workflow graph."""
    
    # Create the workflow
    workflow = StateGraph(RealtimeCameraState)
    
    # Add nodes
    workflow.add_node("initialize_camera", initialize_camera_node)
    workflow.add_node("capture_frame", capture_frame_node)
    workflow.add_node("yolo_detection", yolo_detection_node)
    workflow.add_node("llava_analysis", llava_analysis_node)
    workflow.add_node("voice_announcement", voice_announcement_node)
    workflow.add_node("wait", wait_node)
    workflow.add_node("error_handler", error_handler_realtime)
    
    # Add conditional edges
    workflow.add_conditional_edges(
        "initialize_camera",
        should_continue_realtime,
        {
            "capture_frame": "capture_frame",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "capture_frame",
        should_continue_realtime,
        {
            "yolo_detection": "yolo_detection",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "yolo_detection",
        should_continue_realtime,
        {
            "llava_analysis": "llava_analysis",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "llava_analysis",
        should_continue_realtime,
        {
            "voice_announcement": "voice_announcement",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "voice_announcement",
        should_continue_realtime,
        {
            "capture_frame": "capture_frame",
            "wait": "wait",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "wait",
        should_continue_realtime,
        {
            "capture_frame": "capture_frame",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_edge("error_handler", END)
    
    # Set entry point
    workflow.set_entry_point("initialize_camera")
    
    return workflow


def run_realtime_camera_workflow(
    confidence_threshold: float = 0.5,
    analysis_interval: float = 2.0
) -> str:
    """Run the real-time camera monitoring workflow."""
    
    print("Starting: Starting Real-time Camera Monitoring with YOLO + LLaVA")
    print("=" * 60)
    print("Press Ctrl+C to stop the monitoring")
    print("=" * 60)
    
    # Create workflow
    workflow = create_realtime_camera_workflow()
    
    # Add memory for state persistence
    memory = MemorySaver()
    app = workflow.compile(checkpointer=memory)
    
    # Initial state
    initial_state = RealtimeCameraState(
        confidence_threshold=confidence_threshold,
        analysis_interval=analysis_interval,
        last_analysis_time=time.time()
    )
    
    # Configuration for checkpointer
    config = {
        "configurable": {
            "thread_id": "realtime_camera_thread",
            "checkpoint_ns": "realtime_camera_checkpoint"
        }
    }
    
    try:
        # Run workflow in a loop
        current_state = initial_state
        iteration_count = 0
        
        while current_state.is_running and iteration_count < 100:  # Safety limit
            from utils.loading import print_loading_dots
            print_loading_dots(f"Workflow iteration {iteration_count + 1}")
            
            result = app.invoke(current_state, config=config)
            
            if result.get("error"):
                print(f"Error: Workflow error: {result.get('error')}")
                break
            
            if result.get("status") == "error":
                print(f"Error: Workflow error: {result.get('error')}")
                break
            
            if not result.get("is_running", True):
                print("Stopped: Camera monitoring stopped")
                break
            
            # Update state for next iteration
            current_state = RealtimeCameraState(
                is_running=True,
                confidence_threshold=confidence_threshold,
                analysis_interval=analysis_interval,
                frame_count=result.get("frame_count", current_state.frame_count),
                last_analysis_time=result.get("last_analysis_time", current_state.last_analysis_time),
                detected_objects_history=result.get("detected_objects_history", current_state.detected_objects_history),
                current_objects=result.get("current_objects", current_state.current_objects),
                new_objects=result.get("new_objects", current_state.new_objects),
                analysis_results=result.get("analysis_results", current_state.analysis_results),
                status=result.get("status", "running"),
                frame_path=result.get("frame_path", current_state.frame_path)
            )
            
            iteration_count += 1
            
            # Small delay to prevent overwhelming the system
            time.sleep(0.1)
            
    except KeyboardInterrupt:
        print("\nStopped: Real-time monitoring stopped by user")
        return "Real-time camera monitoring stopped"
    except Exception as e:
        print(f"Error: Real-time monitoring failed: {e}")
        return f"Error: {str(e)}"
    
    return "Real-time camera monitoring completed"
