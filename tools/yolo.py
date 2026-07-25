from pathlib import Path
from typing import Optional

import numpy as np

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


def detect_objects_yolo(image_path: str, confidence_threshold: float, analyze_func) -> str:
	try:
		from ultralytics import YOLO
		yolo_model_path = ROOT / "yolov8n.pt"
		model = YOLO(str(yolo_model_path))
		results = model(image_path)
		if not results:
			return "No results from YOLO."
		result = results[0]
		boxes = result.boxes
		if boxes is None:
			return "No objects detected."
		labels = []
		for b in boxes:
			conf = float(b.conf[0]) if hasattr(b, 'conf') else 0.0
			if conf < confidence_threshold:
				continue
			cls_id = int(b.cls[0]) if hasattr(b, 'cls') else -1
			name = result.names.get(cls_id, f"class_{cls_id}")
			labels.append(name)
		if not labels:
			return "No objects detected above threshold."
		unique = sorted(set(labels))
		
		# If analysis function is provided, use it
		if analyze_func:
			prompt = (
				"Describe these detected objects and the scene context in 6-10 bullets.\n"
				f"Objects: {', '.join(unique)}"
			)
			return analyze_func(image_path, prompt)
		else:
			# Return just the detected objects list
			return f"Detected objects: {', '.join(unique)}"
	except Exception as e:
		return f"Error analyzing objects with YOLO: {e}"


def analyze_objects_with_gemini(image_path: str, detected_objects: str, custom_prompt: str = None, analyze_image=None) -> str:
	"""Analyze detected objects using Gemini Vision with context from YOLO."""
	try:
		# Create analysis prompt
		if custom_prompt:
			prompt = f"Based on the YOLO object detection results: {detected_objects}\n\n{custom_prompt}"
		else:
			prompt = f"Based on the YOLO object detection results: {detected_objects}\n\nAnalyze this image and provide insights about the detected objects, their relationships, and the overall scene context."
		
		# Use existing analyze_image function
		if analyze_image:
			return analyze_image(image_path, prompt)
		else:
			return f"Analysis prompt: {prompt}"
		
	except Exception as e:
		return f"Error analyzing objects with Gemini: {e}"


def detect_and_analyze_objects(image_path: str, confidence_threshold: float = 0.5, custom_prompt: str = None, detect_objects_yolo=None, analyze_objects_with_gemini=None) -> str:
	"""Detect objects with YOLO and analyze with Gemini Vision."""
	try:
		# First detect objects with YOLO
		if detect_objects_yolo:
			yolo_results = detect_objects_yolo(image_path, confidence_threshold, None)
		else:
			yolo_results = "YOLO detection not available"
		
		if "No objects detected" in yolo_results:
			return yolo_results
		
		# Then analyze with Gemini
		if analyze_objects_with_gemini:
			gemini_analysis = analyze_objects_with_gemini(image_path, yolo_results, custom_prompt, None)
		else:
			gemini_analysis = "Gemini analysis not available"
		
		return f"YOLO Detection Results:\n{yolo_results}\n\nGemini Analysis:\n{gemini_analysis}"
		
	except Exception as e:
		return f"Error with detect and analyze: {e}"


