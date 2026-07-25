"""
Camera Workflow with LangGraph
==============================

This module implements a LangGraph workflow for camera operations
including YOLO detection and Ollama analysis.
"""

from typing import Dict, Any
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from .agent_state import CameraWorkflowState
from tools.yolo import detect_objects_yolo
from tools.ollama import analyze_image_with_ollama
from tools.camera import capture_camera_image
from tools.voice import speak_text_async
import time


def capture_image_node(state: CameraWorkflowState) -> Dict[str, Any]:
    """Capture an image from the camera."""
    try:
        print("Camera: Capturing image...")
        
        # If no image path provided, capture from camera
        if not state.image_path or state.image_path == "":
            result = capture_camera_image("workflow_capture.jpg")
            if "Error" in result:
                return {"error": f"Failed to capture image: {result}"}
            state.image_path = "camera/workflow_capture.jpg"
        
        return {
            "step": state.step + 1,
            "status": "image_captured"
        }
    except Exception as e:
        return {"error": f"Image capture failed: {str(e)}"}


def yolo_detection_node(state: CameraWorkflowState) -> Dict[str, Any]:
    """Run YOLO object detection on the image."""
    try:
        print("Detection: Running YOLO object detection...")
        
        # Run YOLO detection
        yolo_result = detect_objects_yolo(
            state.image_path, 
            state.confidence_threshold,
            None  # No analysis function for YOLO-only detection
        )
        
        # Parse detected objects from YOLO result
        detected_objects = []
        if "No objects detected" not in yolo_result:
            # Extract object names from YOLO result
            lines = yolo_result.split('\n')
            for line in lines:
                if ':' in line and not line.startswith('Error'):
                    obj_name = line.split(':')[0].strip()
                    if obj_name and obj_name not in detected_objects:
                        detected_objects.append(obj_name)
        
        return {
            "yolo_results": yolo_result,
            "detected_objects": detected_objects,
            "step": state.step + 1,
            "status": "objects_detected"
        }
    except Exception as e:
        return {"error": f"YOLO detection failed: {str(e)}"}


def ollama_analysis_node(state: CameraWorkflowState) -> Dict[str, Any]:
    """Run Ollama analysis on the image and detected objects."""
    try:
        print("Analysis: Running Ollama analysis...")
        
        # Create analysis prompt
        if state.detected_objects:
            prompt = f"Detected objects: {', '.join(state.detected_objects)}\n\n{state.analysis_prompt}"
        else:
            prompt = f"No objects detected by YOLO. {state.analysis_prompt}"
        
        # Run LLaVA analysis with timeout handling
        from config import ModelConfig
        model_config = ModelConfig()
        
        print(f"Analysis: Running LLaVA vision analysis...")
        analysis_result = analyze_image_with_ollama(
            state.image_path,
            prompt,
            model_config
        )
        
        # If LLaVA timed out or failed, use YOLO results with text analysis
        if "timed out" in analysis_result or "Error" in analysis_result:
            print("Warning: LLaVA analysis failed, using YOLO results with text analysis...")
            from tools.ollama import call_ollama_model
            
            # Use text-only analysis with YOLO results
            text_prompt = f"""Based on the YOLO object detection results, describe what you see:

Detected objects: {', '.join(state.detected_objects) if state.detected_objects else 'No objects detected'}

Please provide a brief description of what this scene likely contains based on the detected objects. Keep it concise and helpful.

Description:"""
            
            messages = [{"role": "user", "content": text_prompt}]
            analysis_result = call_ollama_model(messages, model_config.ollama_model)
        
        return {
            "ollama_analysis": analysis_result,
            "step": state.step + 1,
            "status": "analysis_complete"
        }
    except Exception as e:
        return {"error": f"Ollama analysis failed: {str(e)}"}


def generate_description_node(state: CameraWorkflowState) -> Dict[str, Any]:
    """Generate final description combining YOLO and Ollama results."""
    try:
        print("Generating: Generating final description...")
        
        # Combine YOLO and Ollama results
        description_parts = []
        
        if state.detected_objects:
            description_parts.append(f"Detected objects: {', '.join(state.detected_objects)}")
        
        if state.ollama_analysis:
            description_parts.append(f"Analysis: {state.ollama_analysis}")
        
        final_description = "\n\n".join(description_parts) if description_parts else "No analysis available."
        
        return {
            "final_description": final_description,
            "step": state.step + 1,
            "status": "completed"
        }
    except Exception as e:
        return {"error": f"Description generation failed: {str(e)}"}


def voice_announcement_node(state: CameraWorkflowState) -> Dict[str, Any]:
    """Announce results via voice if available."""
    try:
        if state.final_description:
            print("Voice: Announcing results...")
            from tools.voice import get_default_voice_provider
            provider = get_default_voice_provider()
            speak_text_async(state.final_description[:200], provider=provider)  # Limit length for voice
        
        return {
            "step": state.step + 1,
            "status": "announced"
        }
    except Exception as e:
        print(f"Voice announcement failed: {e}")
        return {
            "step": state.step + 1,
            "status": "announcement_failed"
        }


def should_continue(state: CameraWorkflowState) -> str:
    """Determine the next step in the workflow."""
    if state.error:
        return "error"
    elif state.step >= state.max_steps:
        return "end"
    elif state.status == "image_captured":
        return "yolo_detection"
    elif state.status == "objects_detected":
        return "ollama_analysis"
    elif state.status == "analysis_complete":
        return "generate_description"
    elif state.status == "completed":
        return "voice_announcement"
    elif state.status == "initialized":
        return "capture_image"
    else:
        return "end"


def error_handler(state: CameraWorkflowState) -> Dict[str, Any]:
    """Handle errors in the workflow."""
    return {
        "status": "error",
        "final_description": f"Workflow error: {state.error}"
    }


def create_camera_workflow() -> StateGraph:
    """Create the camera workflow graph."""
    
    # Create the workflow
    workflow = StateGraph(CameraWorkflowState)
    
    # Add nodes
    workflow.add_node("capture_image", capture_image_node)
    workflow.add_node("yolo_detection", yolo_detection_node)
    workflow.add_node("ollama_analysis", ollama_analysis_node)
    workflow.add_node("generate_description", generate_description_node)
    workflow.add_node("voice_announcement", voice_announcement_node)
    workflow.add_node("error_handler", error_handler)
    
    # Add edges
    workflow.add_edge("capture_image", "yolo_detection")
    workflow.add_edge("yolo_detection", "ollama_analysis")
    workflow.add_edge("ollama_analysis", "generate_description")
    workflow.add_edge("generate_description", "voice_announcement")
    workflow.add_edge("voice_announcement", END)
    workflow.add_edge("error_handler", END)
    
    # Add conditional edges
    workflow.add_conditional_edges(
        "capture_image",
        should_continue,
        {
            "yolo_detection": "yolo_detection",
            "error": "error_handler",
            "end": END
        }
    )
    
    # Set entry point
    workflow.set_entry_point("capture_image")
    
    return workflow


def run_camera_workflow(
    image_path: str = "",
    confidence_threshold: float = 0.5,
    analysis_prompt: str = "Describe what you see in this image."
) -> str:
    """Run the complete camera workflow."""
    
    # Create workflow
    workflow = create_camera_workflow()
    
    # Add memory for state persistence with configuration
    memory = MemorySaver()
    app = workflow.compile(checkpointer=memory)
    
    # Initial state
    initial_state = CameraWorkflowState(
        image_path=image_path,
        confidence_threshold=confidence_threshold,
        analysis_prompt=analysis_prompt
    )
    
    # Configuration for checkpointer
    config = {
        "configurable": {
            "thread_id": "camera_thread",
            "checkpoint_ns": "camera_checkpoint"
        }
    }
    
    # Run workflow
    start_time = time.time()
    
    try:
        result = app.invoke(initial_state, config=config)
        execution_time = time.time() - start_time
        
        print(f"Success: Camera workflow completed in {execution_time:.2f} seconds")
        return result.get("final_description", "Workflow completed but no description generated.")
        
    except Exception as e:
        print(f"Error: Camera workflow failed: {e}")
        return f"Workflow error: {str(e)}"
