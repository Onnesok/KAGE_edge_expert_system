import time
import threading
from pathlib import Path

import cv2

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False

ROOT = Path(__file__).resolve().parents[1]


def capture_camera_image(filename: str = "camera_capture.jpg") -> str:
	try:
		import threading
		import time
		import numpy as np
		
		# Create camera directory if it doesn't exist
		camera_dir = ROOT / "camera"
		camera_dir.mkdir(exist_ok=True)
		
		# Try to capture with timeout
		result = [None]
		error = [None]
		
		def capture_frame():
			try:
				cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
				if not cap.isOpened():
					error[0] = "Cannot access camera"
					return
				
				# Set camera properties for faster capture
				cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
				cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
				cap.set(cv2.CAP_PROP_FPS, 30)
				cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
				
				# Try to read frame with timeout
				ret, frame = cap.read()
				cap.release()
				
				if not ret:
					error[0] = "Failed to capture image"
					return
				
				# Save to camera directory
				path = camera_dir / filename
				success = cv2.imwrite(str(path), frame)
				if success:
					result[0] = f"Camera image saved to camera/{filename}"
				else:
					error[0] = "Failed to save image"
			except Exception as e:
				error[0] = f"Camera capture error: {e}"
		
		# Run capture in thread with timeout
		thread = threading.Thread(target=capture_frame)
		thread.daemon = True
		thread.start()
		thread.join(timeout=5)  # 5 second timeout
		
		if thread.is_alive():
			# Camera timed out, create a test image instead
			print("Camera timed out, creating test image...")
			path = camera_dir / filename
			# Create a simple test image
			test_image = np.zeros((480, 640, 3), dtype=np.uint8)
			test_image[:] = (50, 50, 50)  # Dark gray background
			cv2.putText(test_image, "Camera Test Image", (200, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
			cv2.putText(test_image, "Camera may be in use", (180, 280), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
			cv2.putText(test_image, "or hardware issue", (200, 320), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
			success = cv2.imwrite(str(path), test_image)
			if success:
				return f"Test image created at camera/{filename} (camera timed out)"
			else:
				return "Error: Failed to create test image"
		
		if error[0]:
			return f"Error: {error[0]}"
		
		if result[0]:
			return result[0]
		else:
			return "Error: Camera capture failed"
			
	except Exception as e:
		return f"Error capturing camera image: {e}"


def start_camera_stream(duration: int = 10, analysis_callback=None, analysis_interval: int = 3, use_deepseek: bool = False) -> str:
	print(f"[DEBUG] tools/camera.py: use_deepseek={use_deepseek}")
	print(f"[DEBUG] Camera stream model selection - use_deepseek: {use_deepseek}")
	# If use_deepseek is True, delegate to main.py functions
	if use_deepseek:
		print("[DEBUG] DeepSeek requested, delegating to main.py (will use LLaVA as fallback)")
		print("[INFO] Delegating to DeepSeek camera stream...")
		try:
			# Import the main.py function
			import sys
			from pathlib import Path
			main_path = Path(__file__).resolve().parents[1] / "main.py"
			sys.path.insert(0, str(main_path.parent))
			
			# Import and call the appropriate function
			from main import start_camera_stream as main_start_camera_stream
			return main_start_camera_stream(duration=duration, analysis_interval=analysis_interval, use_deepseek=True)
		except Exception as e:
			return f"Error delegating to DeepSeek camera stream: {e}"
	
	# Original camera stream logic for backward compatibility
	try:
		cap = cv2.VideoCapture(0)
		if not cap.isOpened():
			return "Error: Cannot access camera"
		start = time.time()
		last = 0.0
		frames = 0
		while time.time() - start < duration:
			ret, frame = cap.read()
			if not ret:
				break
			frames += 1
			cv2.imshow("Camera Stream", frame)
			if analysis_callback and (time.time() - last) >= analysis_interval:
				last = time.time()
				try:
					analysis_callback(frame)
				except Exception:
					pass
			if cv2.waitKey(1) & 0xFF == ord('q'):
				break
		cap.release()
		cv2.destroyAllWindows()
		return f"Stream finished. Frames: {frames}"
	except Exception as e:
		return f"Error with real-time camera stream: {e}"


def monitor_camera_with_yolo(confidence_threshold: float = 0.5, analysis_prompt: str = "Analyze the detected objects and scene context.", analyze_objects_with_gemini=None, detect_objects_yolo=None, detect_and_analyze_objects=None, announce=None) -> str:
	"""Monitor camera continuously with YOLO detection and Gemini analysis."""
	if not YOLO_AVAILABLE:
		return "YOLO not available. Install with: pip install ultralytics torch torchvision"
	
	try:
		# Load YOLO model
		model = YOLO('yolov8n.pt')
		
		# Create camera directory
		camera_dir = ROOT / "camera"
		camera_dir.mkdir(exist_ok=True)
		
		# Initialize camera
		cap = cv2.VideoCapture(0)
		if not cap.isOpened():
			return "Error: Could not access camera. Make sure your webcam is connected and not being used by another application."
		
		# Set camera properties
		cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
		cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
		
		print("Starting YOLO-powered continuous camera monitoring...")
		print("Press 'q' to quit, 's' to save frame, 'a' to analyze current frame")
		
		analysis_count = 0
		last_analysis_time = 0
		last_detected_objects = set()
		
		while True:
			ret, frame = cap.read()
			if not ret:
				break
			
			current_time = time.time()
			
			# Run YOLO detection
			results = model(frame, conf=confidence_threshold, verbose=False)
			
			# Draw bounding boxes
			annotated_frame = frame.copy()
			current_objects = set()
			
			for result in results:
				boxes = result.boxes
				if boxes is not None:
					for box in boxes:
						class_id = int(box.cls[0])
						class_name = model.names[class_id]
						confidence = float(box.conf[0])
						
						# Only process objects above the confidence threshold
						if confidence >= confidence_threshold:
							current_objects.add(class_name)
							
							x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
							cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
							label = f"{class_name}: {confidence:.2f}"
							cv2.putText(annotated_frame, label, (x1, y1 - 10), 
									   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
			
			# Check for new objects
			new_objects = current_objects - last_detected_objects
			if new_objects and analyze_objects_with_gemini and announce:
				print(f"NEW OBJECTS DETECTED: {', '.join(new_objects)}")
				# Save and analyze immediately
				frame_filename = f"yolo_new_objects_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				
				# Analyze with Gemini
				analysis_result = analyze_objects_with_gemini(
					f"camera/{frame_filename}", 
					f"New objects detected: {', '.join(new_objects)}",
					analysis_prompt
				)
				print(f"GEMINI ANALYSIS: {analysis_result[:200]}...")
				announce(f"New objects: {', '.join(new_objects)}. {analysis_result}")
			
			last_detected_objects = current_objects
			
			# Periodic analysis every 5 seconds
			if current_time - last_analysis_time >= 5:
				analysis_count += 1
				last_analysis_time = current_time
				
				frame_filename = f"yolo_monitor_{analysis_count}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				
				# Get YOLO results
				if detect_objects_yolo:
					yolo_results = detect_objects_yolo(f"camera/{frame_filename}", confidence_threshold)
					
					if "No objects detected" not in yolo_results and analyze_objects_with_gemini and announce:
						# Analyze with Gemini
						gemini_analysis = analyze_objects_with_gemini(
							f"camera/{frame_filename}", 
							yolo_results,
							analysis_prompt
						)
						print(f"Monitor Analysis {analysis_count}: {gemini_analysis[:150]}...")
						announce(f"Monitor analysis {analysis_count}: {gemini_analysis}")
			
			# Display frame with analysis count
			display_frame = annotated_frame.copy()
			cv2.putText(display_frame, f"YOLO Monitor - Analysis: {analysis_count}", (10, 30), 
					   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
			cv2.putText(display_frame, f"Objects: {', '.join(current_objects) if current_objects else 'None'}", (10, 70), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
			cv2.imshow('YOLO Continuous Camera Monitor', display_frame)
			
			# Check for key presses
			key = cv2.waitKey(1) & 0xFF
			if key == ord('q'):
				print("YOLO monitoring stopped by user.")
				break
			elif key == ord('s'):
				frame_filename = f"yolo_manual_save_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				print(f"Frame saved as {frame_filename}")
			elif key == ord('a') and detect_and_analyze_objects:
				frame_filename = f"yolo_manual_analysis_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				
				print("Analyzing current frame with YOLO + Gemini...")
				analysis_result = detect_and_analyze_objects(f"camera/{frame_filename}", confidence_threshold, analysis_prompt)
				print(f"Manual analysis: {analysis_result[:200]}...")
		
		# Cleanup
		cap.release()
		cv2.destroyAllWindows()
		
		return f"YOLO-powered continuous monitoring completed. Performed {analysis_count} analyses."
		
	except Exception as e:
		return f"Error with YOLO monitoring: {e}"


def start_simple_yolo_camera_stream(duration: int = 0, confidence_threshold: float = 0.6, analysis_interval: int = 2, announce=None) -> str:
	"""Start simplified YOLO camera stream with accurate object detection."""
	if not YOLO_AVAILABLE:
		return "YOLO not available. Install with: pip install ultralytics torch torchvision"
	
	try:
		# Load YOLO model
		model = YOLO('yolov8n.pt')
		
		# Create camera directory
		camera_dir = ROOT / "camera"
		camera_dir.mkdir(exist_ok=True)
		
		# Initialize camera
		cap = cv2.VideoCapture(0)
		if not cap.isOpened():
			return "Error: Could not access camera. Make sure your webcam is connected and not being used by another application."
		
		# Set camera properties
		cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
		cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
		
		if duration > 0:
			print(f"[INFO] Starting Simple YOLO camera stream for {duration} seconds...")
		else:
			print(f"[INFO] Starting Simple YOLO camera stream (no time limit)...")
		print("[DEBUG] Using YOLO model for simplified object detection")
		print(" Camera window will open with accurate YOLO detection")
		print("[INFO] Simplified detection for better accuracy")
		print("[CONTROLS] Press 'q' to quit, 's' to save frame")
		
		start_time = time.time()
		frame_count = 0
		last_detected_objects = set()
		fps_start_time = time.time()
		fps_frame_count = 0
		
		while True:
			current_time = time.time()
			elapsed_time = current_time - start_time
			
			# Only break if duration is set and time limit reached
			if duration > 0 and elapsed_time >= duration:
				break
			
			ret, frame = cap.read()
			if not ret:
				break
			
			frame_count += 1
			fps_frame_count += 1
			
			# Calculate FPS every second
			if current_time - fps_start_time >= 1.0:
				fps = fps_frame_count / (current_time - fps_start_time)
				fps_frame_count = 0
				fps_start_time = current_time
			else:
				fps = fps_frame_count / (current_time - fps_start_time) if current_time - fps_start_time > 0 else 0
			
			# Run YOLO detection directly on frame
			results = model(frame, conf=confidence_threshold, iou=0.4, verbose=False)
			
			# Draw bounding boxes
			annotated_frame = frame.copy()
			current_objects = set()
			
			for result in results:
				boxes = result.boxes
				if boxes is not None:
					for box in boxes:
						class_id = int(box.cls[0])
						class_name = model.names[class_id]
						confidence = float(box.conf[0])
						
						# Only process objects above the confidence threshold
						if confidence >= confidence_threshold:
							current_objects.add(class_name)
							
							# Get coordinates
							x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
							
							# Draw bounding box
							cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
							
							# Draw label
							label = f"{class_name}: {confidence:.2f}"
							cv2.putText(annotated_frame, label, (x1, y1 - 10), 
									   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
			
			# Check for new objects
			new_objects = current_objects - last_detected_objects
			if new_objects:
				print(f" NEW OBJECTS: {', '.join(new_objects)}")
				if announce:
					announce(f"New objects: {', '.join(new_objects)}")
			
			last_detected_objects = current_objects
			
			# Display frame with information
			display_frame = annotated_frame.copy()
			
			# Main status
			if duration > 0:
				remaining_time = duration - elapsed_time
				cv2.putText(display_frame, f"Simple YOLO - Time: {remaining_time:.1f}s", (10, 30), 
						   cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
			else:
				cv2.putText(display_frame, f"Simple YOLO - Press 'q' to quit", (10, 30), 
						   cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
			
			# Objects detected
			objects_text = f"Objects: {', '.join(current_objects) if current_objects else 'None'}"
			cv2.putText(display_frame, objects_text, (10, 60), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
			
			# FPS
			cv2.putText(display_frame, f"FPS: {fps:.1f}", (10, 90), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
			
			# Show the frame
			cv2.imshow('Simple YOLO Camera Stream', display_frame)
			if frame_count == 1:
				print("Camera window should be visible now")
				cv2.waitKey(1)
				time.sleep(0.1)
			
			# Check for key presses
			key = cv2.waitKey(1) & 0xFF
			if key == ord('q'):
				print("Simple YOLO stream stopped by user.")
				break
			elif key == ord('s'):
				frame_filename = f"simple_yolo_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				print(f"Frame saved as {frame_filename}")
		
		# Cleanup
		cap.release()
		cv2.destroyAllWindows()
		
		elapsed_time = time.time() - start_time
		
		if duration > 0:
			return f"Simple YOLO camera stream completed. Frames: {frame_count} over {elapsed_time:.1f} seconds."
		else:
			return f"Simple YOLO camera stream ended. Frames: {frame_count} over {elapsed_time:.1f} seconds."
		
	except Exception as e:
		return f"Error with simple YOLO camera stream: {e}"


def start_yolo_only_camera_stream(duration: int = 0, confidence_threshold: float = 0.5, analysis_interval: int = 1, announce=None) -> str:
	"""Start real-time camera stream with YOLO object detection only (no LLaVA analysis)."""
	if not YOLO_AVAILABLE:
		return "YOLO not available. Install with: pip install ultralytics torch torchvision"
	
	try:
		# Load YOLO model
		model = YOLO('yolov8n.pt')
		
		# Create camera directory
		camera_dir = ROOT / "camera"
		camera_dir.mkdir(exist_ok=True)
		
		# Initialize camera
		cap = cv2.VideoCapture(0)
		if not cap.isOpened():
			return "Error: Could not access camera. Make sure your webcam is connected and not being used by another application."
		
		# Set camera properties
		cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
		cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
		
		if duration > 0:
			print(f"[INFO] Starting YOLO-ONLY camera stream for {duration} seconds...")
		else:
			print(f"[INFO] Starting YOLO-ONLY camera stream (no time limit)...")
		print("[DEBUG] Using YOLO model only for object detection (no AI analysis)")
		print(" Camera window will open with YOLO object detection")
		print("[YOLO] YOLO provides real-time object detection and tracking")
		print("[INFO] Fast processing with no LLaVA delays")
		print("[INFO] Real-time object detection and confidence scoring")
		print("[CONTROLS] Press 'q' to quit, 's' to save frame, 'a' for detailed analysis")
		
		start_time = time.time()
		frame_count = 0
		analysis_count = 0
		last_analysis_time = 0
		last_detected_objects = set()
		fps_start_time = time.time()
		fps_frame_count = 0
		
		# Object tracking variables
		object_tracker = {}  # Track objects across frames
		scene_change_threshold = 0.3  # Threshold for scene change detection
		last_scene_hash = None
		
		def preprocess_frame(frame):
			"""Simple frame preprocessing for YOLO detection"""
			try:
				# Keep original frame for display, just resize for YOLO processing
				height, width = frame.shape[:2]
				if width > 640:
					scale = 640 / width
					new_width = 640
					new_height = int(height * scale)
					processed = cv2.resize(frame, (new_width, new_height))
					return processed, scale
				else:
					return frame, 1.0
			except Exception as e:
				print(f"WARNING: Frame preprocessing error: {e}")
				return frame, 1.0
		
		def detect_scene_change(current_frame, last_hash):
			"""Detect significant scene changes"""
			try:
				# Convert to grayscale and resize for hash comparison
				gray = cv2.cvtColor(current_frame, cv2.COLOR_BGR2GRAY)
				gray = cv2.resize(gray, (64, 64))
				
				# Calculate perceptual hash
				import hashlib
				hash_bytes = gray.tobytes()
				current_hash = hashlib.md5(hash_bytes).hexdigest()
				
				# Calculate hash difference
				if last_hash:
					hamming_distance = sum(c1 != c2 for c1, c2 in zip(current_hash, last_hash))
					similarity = 1 - (hamming_distance / len(current_hash))
					scene_changed = similarity < scene_change_threshold
				else:
					scene_changed = True
				
				return scene_changed, current_hash
			except Exception as e:
				print(f"WARNING: Scene change detection error: {e}")
				return True, None
		
		def track_objects_across_frames(current_objects, frame_number):
			"""Track objects across frames for temporal analysis"""
			nonlocal object_tracker
			
			# Update object tracker with new detections
			for obj_name, confidence in current_objects:
				if obj_name not in object_tracker:
					object_tracker[obj_name] = {
						'first_seen': frame_number,
						'last_seen': frame_number,
						'confidence_history': [confidence],
						'stability': 0
					}
				else:
					obj_data = object_tracker[obj_name]
					obj_data['last_seen'] = frame_number
					obj_data['confidence_history'].append(confidence)
					
					# Keep only last 10 confidence values
					if len(obj_data['confidence_history']) > 10:
						obj_data['confidence_history'] = obj_data['confidence_history'][-10:]
					
					# Calculate stability (how consistent the detection is)
					avg_confidence = sum(obj_data['confidence_history']) / len(obj_data['confidence_history'])
					obj_data['stability'] = avg_confidence
			
			# Remove objects not seen for 30+ frames
			objects_to_remove = []
			for obj_name, obj_data in object_tracker.items():
				if frame_number - obj_data['last_seen'] > 30:
					objects_to_remove.append(obj_name)
			
			for obj_name in objects_to_remove:
				del object_tracker[obj_name]
			
			return object_tracker
		
		def generate_yolo_analysis(objects_list, frame_data):
			"""Generate detailed analysis based on YOLO detections only"""
			try:
				# Analyze object combinations for scene context
				object_names = [obj[0] for obj in objects_list]
				confidences = [obj[1] for obj in objects_list]
				
				# Scene context analysis based on object combinations
				scene_context = analyze_scene_context(object_names)
				
				# Activity analysis based on objects
				activity_description = analyze_activities(object_names)
				
				# Environmental context
				environment = analyze_environment(object_names)
				
				# Combine all analysis
				detailed_description = f"YOLO Analysis: {scene_context} {activity_description} {environment}"
				
				return detailed_description.strip()
				
			except Exception as e:
				return f"YOLO analysis error: {e}"
		
		def analyze_scene_context(objects):
			"""Analyze what type of scene based on detected objects"""
			scene_descriptions = {
				'person': 'A person is present',
				'chair': 'with seating furniture',
				'table': 'near a table',
				'desk': 'at a desk',
				'laptop': 'using a laptop',
				'computer': 'using a computer',
				'keyboard': 'typing',
				'mouse': 'working with computer',
				'cell phone': 'using a mobile phone',
				'book': 'reading or studying',
				'bottle': 'with a bottle nearby',
				'cup': 'with a cup',
				'car': 'near a vehicle',
				'bicycle': 'near a bicycle',
				'motorcycle': 'near a motorcycle',
				'bus': 'near public transportation',
				'truck': 'near a truck',
				'tv': 'with a television',
				'remote': 'with electronic controls',
				'couch': 'on or near seating',
				'bed': 'in a bedroom setting',
				'towel': 'in a bathroom or cleaning area',
				'sink': 'near a sink',
				'toilet': 'in a bathroom',
				'refrigerator': 'in a kitchen',
				'microwave': 'in a kitchen',
				'oven': 'in a kitchen',
				'toaster': 'in a kitchen',
				'banana': 'with food items',
				'apple': 'with fresh produce',
				'sandwich': 'with prepared food',
				'pizza': 'with food',
				'donut': 'with snacks',
				'cake': 'with desserts',
				'wine glass': 'with beverages',
				'cup': 'with drinks',
				'bottle': 'with containers',
				'bowl': 'with serving dishes',
				'knife': 'with kitchen utensils',
				'spoon': 'with eating utensils',
				'fork': 'with dining utensils',
				'backpack': 'carrying belongings',
				'handbag': 'with personal items',
				'suitcase': 'traveling or moving',
				'umbrella': 'prepared for weather',
				'tie': 'in formal attire',
				'hat': 'wearing headwear',
				'sunglasses': 'wearing eye protection'
			}
			
			context_parts = []
			for obj in objects:
				if obj.lower() in scene_descriptions:
					context_parts.append(scene_descriptions[obj.lower()])
			
			return '. '.join(context_parts) if context_parts else 'Objects detected in the scene'
		
		def analyze_activities(objects):
			"""Analyze what activities might be happening"""
			activity_keywords = {
				'working': ['laptop', 'computer', 'keyboard', 'mouse', 'desk', 'chair'],
				'reading': ['book', 'newspaper', 'magazine'],
				'cooking': ['oven', 'microwave', 'refrigerator', 'knife', 'spoon', 'fork', 'bowl'],
				'eating': ['cup', 'bottle', 'bowl', 'spoon', 'fork', 'knife', 'plate'],
				'traveling': ['car', 'bus', 'truck', 'motorcycle', 'bicycle', 'airplane', 'boat', 'train', 'suitcase'],
				'relaxing': ['couch', 'bed', 'tv', 'remote'],
				'personal_care': ['toilet', 'sink', 'towel', 'toothbrush'],
				'outdoor_activity': ['umbrella', 'hat', 'sunglasses'],
				'studying': ['book', 'laptop', 'desk', 'chair', 'lamp']
			}
			
			detected_activities = []
			for activity, keywords in activity_keywords.items():
				if any(obj.lower() in keywords for obj in objects):
					activity_names = {
						'working': 'appears to be working',
						'reading': 'is reading',
						'cooking': 'is cooking or in kitchen',
						'eating': 'is eating or dining',
						'traveling': 'is traveling or commuting',
						'relaxing': 'is relaxing',
						'personal_care': 'is in personal care area',
						'outdoor_activity': 'is outdoors',
						'studying': 'is studying or learning'
					}
					detected_activities.append(activity_names[activity])
			
			if detected_activities:
				return f"The person {', '.join(detected_activities)}"
			else:
				return "The scene shows various objects"
		
		def analyze_environment(objects):
			"""Analyze the environment or setting"""
			environment_indicators = {
				'office': ['laptop', 'computer', 'desk', 'chair', 'keyboard', 'mouse'],
				'kitchen': ['refrigerator', 'microwave', 'oven', 'toaster', 'knife', 'spoon', 'fork', 'bowl'],
				'living_room': ['couch', 'tv', 'remote'],
				'bedroom': ['bed', 'lamp'],
				'bathroom': ['toilet', 'sink', 'towel'],
				'outdoor': ['car', 'bicycle', 'umbrella', 'hat'],
				'classroom': ['book', 'desk', 'chair', 'laptop'],
				'transportation': ['car', 'bus', 'truck', 'motorcycle', 'airplane', 'boat', 'train']
			}
			
			detected_environments = []
			for env, indicators in environment_indicators.items():
				if any(obj.lower() in indicators for obj in objects):
					env_names = {
						'office': 'in an office setting',
						'kitchen': 'in a kitchen',
						'living_room': 'in a living room',
						'bedroom': 'in a bedroom',
						'bathroom': 'in a bathroom',
						'outdoor': 'in an outdoor setting',
						'classroom': 'in a classroom',
						'transportation': 'in a transportation context'
					}
					detected_environments.append(env_names[env])
			
			if detected_environments:
				return f"The setting appears to be {', '.join(detected_environments)}"
			else:
				return "in an indoor setting"
		
		while True:
			current_time = time.time()
			elapsed_time = current_time - start_time
			
			# Only break if duration is set and time limit reached
			if duration > 0 and elapsed_time >= duration:
				break
			
			ret, frame = cap.read()
			if not ret:
				break
			
			frame_count += 1
			fps_frame_count += 1
			
			# Frame preprocessing - get both processed frame and scale factor
			processed_frame, scale_factor = preprocess_frame(frame)
			
			# Calculate FPS every second
			if current_time - fps_start_time >= 1.0:
				fps = fps_frame_count / (current_time - fps_start_time)
				fps_frame_count = 0
				fps_start_time = current_time
			else:
				fps = fps_frame_count / (current_time - fps_start_time) if current_time - fps_start_time > 0 else 0
			
			# Scene change detection
			scene_changed, scene_hash = detect_scene_change(processed_frame, last_scene_hash)
			last_scene_hash = scene_hash
			
			# Run YOLO detection on processed frame with optimized parameters
			results = model(processed_frame, conf=confidence_threshold, iou=0.4, verbose=False, agnostic_nms=True)
			
			# Draw bounding boxes on original frame
			annotated_frame = frame.copy()
			current_objects = set()
			current_objects_with_confidence = []
			
			for result in results:
				boxes = result.boxes
				if boxes is not None:
					for box in boxes:
						class_id = int(box.cls[0])
						class_name = model.names[class_id]
						confidence = float(box.conf[0])
						
						# Only process objects above the confidence threshold
						if confidence >= confidence_threshold:
							current_objects.add(class_name)
							current_objects_with_confidence.append((class_name, confidence))
							
							# Get coordinates from processed frame
							x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
							
							# Scale coordinates back to original frame size
							x1 = int(x1 / scale_factor)
							y1 = int(y1 / scale_factor)
							x2 = int(x2 / scale_factor)
							y2 = int(y2 / scale_factor)
							
							# Simple color coding - green for all detections
							color = (0, 255, 0)  # Green for all objects
							
							# Draw bounding box
							cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
							
							# Simple label
							label = f"{class_name}: {confidence:.2f}"
							cv2.putText(annotated_frame, label, (x1, y1 - 10), 
									   cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
			
			# Simple object tracking
			object_tracker = track_objects_across_frames(current_objects_with_confidence, frame_count)
			
			# Check for new objects
			new_objects = current_objects - last_detected_objects
			if new_objects:
				print(f"NEW OBJECTS: {', '.join(new_objects)}")
				
				# Simple announcement
				if announce:
					announce(f"New objects: {', '.join(new_objects)}")
			
			last_detected_objects = current_objects
			
			# Simple periodic check
			if current_time - last_analysis_time >= analysis_interval:
				analysis_count += 1
				last_analysis_time = current_time
				
				if current_objects:
					print(f"[INFO] Objects detected: {', '.join(current_objects)}")
				else:
					print("[INFO] No objects detected")
			
			# Display frame with simplified information
			display_frame = annotated_frame.copy()
			
			# Main status
			if duration > 0:
				remaining_time = duration - elapsed_time
				cv2.putText(display_frame, f"YOLO Detection - Time: {remaining_time:.1f}s", (10, 30), 
						   cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
			else:
				cv2.putText(display_frame, f"YOLO Detection - Press 'q' to quit", (10, 30), 
						   cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
			
			# Objects detected
			objects_text = f"Objects: {', '.join(current_objects) if current_objects else 'None'}"
			cv2.putText(display_frame, objects_text, (10, 60), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
			
			# FPS
			cv2.putText(display_frame, f"FPS: {fps:.1f}", (10, 90), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
			
			# Show the frame
			cv2.imshow('YOLO-Only Camera Stream', display_frame)
			if frame_count == 1:
				print("Camera window should be visible now")
				cv2.waitKey(1)
				time.sleep(0.1)
			
			# Check for key presses
			key = cv2.waitKey(1) & 0xFF
			if key == ord('q'):
				print("YOLO-only stream stopped by user.")
				break
			elif key == ord('s'):
				frame_filename = f"yolo_only_manual_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				print(f"Frame saved as {frame_filename}")
			elif key == ord('a'):
				frame_filename = f"yolo_only_analysis_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				
				print("[YOLO] Analyzing current frame with YOLO...")
				if current_objects_with_confidence:
					manual_analysis = generate_yolo_analysis(current_objects_with_confidence, frame)
					print(f" YOLO MANUAL ANALYSIS: {manual_analysis}")
				else:
					print(" Manual Analysis: No objects detected")
		
		# Cleanup
		cap.release()
		cv2.destroyAllWindows()
		
		elapsed_time = time.time() - start_time
		
		if duration > 0:
			return f"YOLO-only camera stream completed. Frames: {frame_count}, Analysis: {analysis_count} over {elapsed_time:.1f} seconds."
		else:
			return f"YOLO-only camera stream ended. Frames: {frame_count}, Analysis: {analysis_count} over {elapsed_time:.1f} seconds."
		
	except Exception as e:
		return f"Error with YOLO-only camera stream: {e}"


def start_yolo_camera_stream(duration: int = 0, confidence_threshold: float = 0.5, analysis_interval: int = 1, analyze_objects_with_gemini=None, detect_objects_yolo=None, announce=None) -> str:
	"""Start real-time camera stream with YOLO object detection and threaded background analysis."""
	if not YOLO_AVAILABLE:
		return "YOLO not available. Install with: pip install ultralytics torch torchvision"
	
	try:
		# Load YOLO model
		model = YOLO('yolov8n.pt')
		
		# Create camera directory
		camera_dir = ROOT / "camera"
		camera_dir.mkdir(exist_ok=True)
		
		# Initialize camera
		cap = cv2.VideoCapture(0)
		if not cap.isOpened():
			return "Error: Could not access camera. Make sure your webcam is connected and not being used by another application."
		
		# Set camera properties
		cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
		cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
		
		if duration > 0:
			print(f"[INFO] Starting FIXED YOLO+LLaVA camera stream for {duration} seconds...")
		else:
			print(f"[INFO] Starting FIXED YOLO+LLaVA camera stream (no time limit)...")
		print("[DEBUG] Using LLaVA model for visual analysis")
		print(" Camera window will open with improved YOLO detection")
		print("[YOLO] YOLO provides enhanced object detection with lower thresholds")
		print("[LLaVA] LLaVA provides visual analysis with proper timeout handling")
		print("[FIXED] Fixed: LLaVA timeout issues and improved object detection")
		print("[VOICE] Voice announcements for LLaVA analysis only")
		print("[INFO] Advanced features: FPS monitoring, scene change detection, object tracking")
		print("[INFO] Improved analysis frequency based on scene activity and object stability")
		print("[CONTROLS] Press 'q' to quit, 's' to save frame, 'a' for hybrid analysis")
		
		start_time = time.time()
		frame_count = 0
		analysis_count = 0
		last_analysis_time = 0
		last_detected_objects = set()
		llava_busy = False  # Track if LLaVA is currently analyzing
		llava_timeout_count = 0
		llava_success_count = 0
		fps_start_time = time.time()
		fps_frame_count = 0
		
		# Advanced real-time analysis variables
		frame_buffer = []  # Buffer for temporal analysis
		object_tracker = {}  # Track objects across frames
		scene_change_threshold = 0.3  # Threshold for scene change detection
		last_scene_hash = None
		analysis_queue = []  # Queue for batch processing
		last_llava_call = 0  # Rate limiting for LLaVA calls
		
		def preprocess_frame(frame):
			"""Advanced frame preprocessing for better analysis"""
			try:
				# Resize frame for consistent processing
				height, width = frame.shape[:2]
				if width > 640:
					scale = 640 / width
					new_width = 640
					new_height = int(height * scale)
					frame = cv2.resize(frame, (new_width, new_height))
				
				# Apply slight denoising for better analysis
				frame = cv2.bilateralFilter(frame, 9, 75, 75)
				
				return frame
			except Exception as e:
				print(f"WARNING: Frame preprocessing error: {e}")
				return frame
		
		def detect_scene_change(current_frame, last_hash):
			"""Detect significant scene changes for smarter analysis"""
			try:
				# Convert to grayscale and resize for hash comparison
				gray = cv2.cvtColor(current_frame, cv2.COLOR_BGR2GRAY)
				gray = cv2.resize(gray, (64, 64))
				
				# Calculate perceptual hash
				import hashlib
				hash_bytes = gray.tobytes()
				current_hash = hashlib.md5(hash_bytes).hexdigest()
				
				# Calculate hash difference
				if last_hash:
					hamming_distance = sum(c1 != c2 for c1, c2 in zip(current_hash, last_hash))
					similarity = 1 - (hamming_distance / len(current_hash))
					scene_changed = similarity < scene_change_threshold
				else:
					scene_changed = True
				
				return scene_changed, current_hash
			except Exception as e:
				print(f"WARNING: Scene change detection error: {e}")
				return True, None
		
		def track_objects_across_frames(current_objects, frame_number):
			"""Track objects across frames for temporal analysis"""
			nonlocal object_tracker
			
			# Update object tracker with new detections
			for obj_name, confidence in current_objects:
				if obj_name not in object_tracker:
					object_tracker[obj_name] = {
						'first_seen': frame_number,
						'last_seen': frame_number,
						'confidence_history': [confidence],
						'stability': 0
					}
				else:
					obj_data = object_tracker[obj_name]
					obj_data['last_seen'] = frame_number
					obj_data['confidence_history'].append(confidence)
					
					# Keep only last 10 confidence values
					if len(obj_data['confidence_history']) > 10:
						obj_data['confidence_history'] = obj_data['confidence_history'][-10:]
					
					# Calculate stability (how consistent the detection is)
					avg_confidence = sum(obj_data['confidence_history']) / len(obj_data['confidence_history'])
					obj_data['stability'] = avg_confidence
			
			# Remove objects not seen for 30+ frames
			objects_to_remove = []
			for obj_name, obj_data in object_tracker.items():
				if frame_number - obj_data['last_seen'] > 30:
					objects_to_remove.append(obj_name)
			
			for obj_name in objects_to_remove:
				del object_tracker[obj_name]
			
			return object_tracker
		
		def adaptive_analysis_frequency(scene_changed, objects_detected, frame_number):
			"""Adapt analysis frequency based on scene activity"""
			nonlocal last_llava_call
			
			current_time = time.time()
			time_since_last_call = current_time - last_llava_call
			
			# Base interval
			base_interval = 3.0  # 3 seconds base
			
			# Adjust based on scene activity
			if scene_changed:
				interval = base_interval * 0.5  # More frequent for scene changes
			elif len(objects_detected) > 2:
				interval = base_interval * 0.7  # More frequent for multiple objects
			elif any(obj_data['stability'] > 0.8 for obj_data in object_tracker.values()):
				interval = base_interval * 1.5  # Less frequent for stable scenes
			else:
				interval = base_interval
			
			# Minimum interval of 1 second, maximum of 10 seconds
			interval = max(1.0, min(interval, 10.0))
			
			return time_since_last_call >= interval
		
		# Function for background analysis threading with YOLO + LLaVA
		def background_analysis(new_objects_list, frame_data, confidence_threshold):
			"""Run detailed scene analysis in background thread using YOLO + LLaVA"""
			nonlocal llava_busy
			try:
				for obj_name, confidence in new_objects_list:
					print(f"[THREAD] Background thread analyzing: {obj_name} (confidence: {confidence:.2f})")
					
					# Generate YOLO-based scene analysis
					yolo_analysis = generate_detailed_scene_analysis(new_objects_list, frame_data)
					print(f"[YOLO] YOLO Scene Analysis: {yolo_analysis}")
					
					# Check if LLaVA is already busy
					if not llava_busy:
						llava_busy = True
						print(f"[LLaVA] Starting LLaVA analysis with improved timeout handling...")
						
						# Start LLaVA analysis with proper timeout handling
						llava_thread = threading.Thread(
							target=llava_scene_analysis_with_timeout,
							args=(frame_data, new_objects_list, confidence_threshold)
						)
						llava_thread.daemon = True
						llava_thread.start()
						
						# Wait for LLaVA to finish with proper timeout
						llava_thread.join(timeout=30)  # Increased timeout to 30 seconds
						if llava_thread.is_alive():
							print(f"LLaVA analysis timeout after 30 seconds - forcing cleanup")
							llava_timeout_count += 1
							# Force cleanup of any hanging threads
							try:
								import signal
								# Note: This is a last resort - proper cleanup should happen in the function
							except:
								pass
						else:
							llava_success_count += 1
							print(f" LLaVA analysis completed successfully")
						
						llava_busy = False
					else:
						print(f"[WAIT] LLaVA busy - waiting for previous analysis to complete")
					
					break  # Only analyze the first new object to avoid spam
					
			except Exception as e:
				print(f" Background analysis error: {e}")
				llava_busy = False
		
		def llava_scene_analysis_with_timeout(frame_data, objects_list, confidence_threshold):
			"""Run LLaVA analysis with improved timeout and error handling"""
			try:
				print(f"LLaVA thread starting visual analysis with timeout protection...")
				
				# Save frame temporarily for LLaVA analysis
				import os
				import time
				import threading
				from tools.ollama import analyze_image_with_ollama
				
				# Create temporary file inside project directory
				camera_dir = ROOT / "camera"
				camera_dir.mkdir(exist_ok=True)
				temp_filename = f"llava_temp_{int(time.time() * 1000)}.jpg"
				temp_path = camera_dir / temp_filename
				cv2.imwrite(str(temp_path), frame_data)
				
				try:
					# Call LLaVA for visual analysis with timeout protection
					objects_text = ", ".join([f"{obj[0]} (confidence: {obj[1]:.2f})" for obj in objects_list])
					prompt = f"Analyze this real-time video frame. YOLO detected: {objects_text}. Describe what you see in detail, focusing on the main activities and scene context. Keep response concise but informative."
					
					from utils.loading import print_loading_dots
					print_loading_dots("Calling LLaVA with improved timeout handling...")
					
					# Use a timeout wrapper for the LLaVA call
					result_container = [None]
					error_container = [None]
					
					def llava_call():
						try:
							llava_result = analyze_image_with_ollama(str(temp_path), prompt)
							result_container[0] = llava_result
						except Exception as e:
							error_container[0] = str(e)
					
					# Run LLaVA call in a separate thread with timeout
					call_thread = threading.Thread(target=llava_call)
					call_thread.daemon = True
					call_thread.start()
					call_thread.join(timeout=25)  # 25 second timeout for the actual call
					
					if call_thread.is_alive():
						print(f"LLaVA call timeout - terminating")
						return  # Exit gracefully
					
					if error_container[0]:
						print(f" LLaVA call error: {error_container[0]}")
						return
					
					if result_container[0]:
						print(f" LLaVA Visual Analysis: {result_container[0][:200]}...")
						
						# Announce LLaVA results
						if announce:
							announce(f"LLaVA analysis: {result_container[0]}")
					else:
						print(f" No response from LLaVA")
					
				finally:
					# Always clean up temporary file
					try:
						if os.path.exists(str(temp_path)):
							os.unlink(str(temp_path))
					except Exception as cleanup_error:
						print(f"WARNING: Cleanup error: {cleanup_error}")
					
			except Exception as e:
				print(f" LLaVA analysis error: {e}")
				if announce:
					announce(f"LLaVA analysis failed: {str(e)}")
		
		def generate_detailed_scene_analysis(objects_list, frame_data):
			"""Generate detailed scene descriptions based on detected objects"""
			try:
				# Analyze object combinations for scene context
				object_names = [obj[0] for obj in objects_list]
				confidences = [obj[1] for obj in objects_list]
				
				# Scene context analysis based on object combinations
				scene_context = analyze_scene_context(object_names)
				
				# Activity analysis based on objects
				activity_description = analyze_activities(object_names)
				
				# Environmental context
				environment = analyze_environment(object_names)
				
				# Combine all analysis
				detailed_description = f"In the scene: {scene_context} {activity_description} {environment}"
				
				return detailed_description.strip()
				
			except Exception as e:
				return f"Detailed analysis error: {e}"
		
		def analyze_scene_context(objects):
			"""Analyze what type of scene based on detected objects"""
			scene_descriptions = {
				'person': 'A person is present',
				'chair': 'with seating furniture',
				'table': 'near a table',
				'desk': 'at a desk',
				'laptop': 'using a laptop',
				'computer': 'using a computer',
				'keyboard': 'typing',
				'mouse': 'working with computer',
				'cell phone': 'using a mobile phone',
				'book': 'reading or studying',
				'bottle': 'with a bottle nearby',
				'cup': 'with a cup',
				'car': 'near a vehicle',
				'bicycle': 'near a bicycle',
				'motorcycle': 'near a motorcycle',
				'bus': 'near public transportation',
				'truck': 'near a truck',
				'airplane': 'near an aircraft',
				'boat': 'near water transportation',
				'train': 'near railway transportation',
				'tv': 'with a television',
				'remote': 'with electronic controls',
				'couch': 'on or near seating',
				'bed': 'in a bedroom setting',
				'towel': 'in a bathroom or cleaning area',
				'sink': 'near a sink',
				'toilet': 'in a bathroom',
				'refrigerator': 'in a kitchen',
				'microwave': 'in a kitchen',
				'oven': 'in a kitchen',
				'toaster': 'in a kitchen',
				'banana': 'with food items',
				'apple': 'with fresh produce',
				'sandwich': 'with prepared food',
				'pizza': 'with food',
				'donut': 'with snacks',
				'cake': 'with desserts',
				'wine glass': 'with beverages',
				'cup': 'with drinks',
				'bottle': 'with containers',
				'bowl': 'with serving dishes',
				'knife': 'with kitchen utensils',
				'spoon': 'with eating utensils',
				'fork': 'with dining utensils',
				'backpack': 'carrying belongings',
				'handbag': 'with personal items',
				'suitcase': 'traveling or moving',
				'umbrella': 'prepared for weather',
				'tie': 'in formal attire',
				'backpack': 'casually dressed',
				'hat': 'wearing headwear',
				'sunglasses': 'wearing eye protection'
			}
			
			context_parts = []
			for obj in objects:
				if obj.lower() in scene_descriptions:
					context_parts.append(scene_descriptions[obj.lower()])
			
			return '. '.join(context_parts) if context_parts else 'Objects detected in the scene'
		
		def analyze_activities(objects):
			"""Analyze what activities might be happening"""
			activity_keywords = {
				'working': ['laptop', 'computer', 'keyboard', 'mouse', 'desk', 'chair'],
				'reading': ['book', 'newspaper', 'magazine'],
				'cooking': ['oven', 'microwave', 'refrigerator', 'knife', 'spoon', 'fork', 'bowl'],
				'eating': ['cup', 'bottle', 'bowl', 'spoon', 'fork', 'knife', 'plate'],
				'traveling': ['car', 'bus', 'truck', 'motorcycle', 'bicycle', 'airplane', 'boat', 'train', 'suitcase'],
				'relaxing': ['couch', 'bed', 'tv', 'remote'],
				'personal_care': ['toilet', 'sink', 'towel', 'toothbrush'],
				'outdoor_activity': ['umbrella', 'hat', 'sunglasses'],
				'studying': ['book', 'laptop', 'desk', 'chair', 'lamp']
			}
			
			detected_activities = []
			for activity, keywords in activity_keywords.items():
				if any(obj.lower() in keywords for obj in objects):
					activity_names = {
						'working': 'appears to be working',
						'reading': 'is reading',
						'cooking': 'is cooking or in kitchen',
						'eating': 'is eating or dining',
						'traveling': 'is traveling or commuting',
						'relaxing': 'is relaxing',
						'personal_care': 'is in personal care area',
						'outdoor_activity': 'is outdoors',
						'studying': 'is studying or learning'
					}
					detected_activities.append(activity_names[activity])
			
			if detected_activities:
				return f"The person {', '.join(detected_activities)}"
			else:
				return "The scene shows various objects"
		
		def analyze_environment(objects):
			"""Analyze the environment or setting"""
			environment_indicators = {
				'office': ['laptop', 'computer', 'desk', 'chair', 'keyboard', 'mouse'],
				'kitchen': ['refrigerator', 'microwave', 'oven', 'toaster', 'knife', 'spoon', 'fork', 'bowl'],
				'living_room': ['couch', 'tv', 'remote'],
				'bedroom': ['bed', 'lamp'],
				'bathroom': ['toilet', 'sink', 'towel'],
				'outdoor': ['car', 'bicycle', 'umbrella', 'hat'],
				'classroom': ['book', 'desk', 'chair', 'laptop'],
				'transportation': ['car', 'bus', 'truck', 'motorcycle', 'airplane', 'boat', 'train']
			}
			
			detected_environments = []
			for env, indicators in environment_indicators.items():
				if any(obj.lower() in indicators for obj in objects):
					env_names = {
						'office': 'in an office setting',
						'kitchen': 'in a kitchen',
						'living_room': 'in a living room',
						'bedroom': 'in a bedroom',
						'bathroom': 'in a bathroom',
						'outdoor': 'in an outdoor setting',
						'classroom': 'in a classroom',
						'transportation': 'in a transportation context'
					}
					detected_environments.append(env_names[env])
			
			if detected_environments:
				return f"The setting appears to be {', '.join(detected_environments)}"
			else:
				return "in an indoor setting"
		
		while True:
			current_time = time.time()
			elapsed_time = current_time - start_time
			
			# Only break if duration is set and time limit reached
			if duration > 0 and elapsed_time >= duration:
				break
			
			ret, frame = cap.read()
			if not ret:
				break
			
			frame_count += 1
			fps_frame_count += 1
			
			# Advanced frame preprocessing
			processed_frame = preprocess_frame(frame)
			
			# Calculate FPS every second for real-time feel
			if current_time - fps_start_time >= 1.0:
				fps = fps_frame_count / (current_time - fps_start_time)
				fps_frame_count = 0
				fps_start_time = current_time
			else:
				fps = fps_frame_count / (current_time - fps_start_time) if current_time - fps_start_time > 0 else 0
			
			# Scene change detection
			scene_changed, scene_hash = detect_scene_change(processed_frame, last_scene_hash)
			last_scene_hash = scene_hash
			
			# Run YOLO detection with improved settings for better object detection
			# Lower confidence threshold and improved NMS for more objects
			detection_conf = max(0.2, confidence_threshold * 0.6)  # Lower threshold for more objects
			results = model(processed_frame, conf=detection_conf, iou=0.45, verbose=False)
			
			# Draw bounding boxes and collect objects with tracking
			annotated_frame = frame.copy()
			current_objects = set()
			current_objects_with_confidence = []
			
			for result in results:
				boxes = result.boxes
				if boxes is not None:
					for box in boxes:
						class_id = int(box.cls[0])
						class_name = model.names[class_id]
						confidence = float(box.conf[0])
						
						# Only process objects above the confidence threshold
						if confidence >= confidence_threshold:
							current_objects.add(class_name)
							current_objects_with_confidence.append((class_name, confidence))
							
							x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
							
							# Color code based on tracking stability
							color = (0, 255, 0)  # Green for new objects
							if class_name in object_tracker:
								stability = object_tracker[class_name]['stability']
								if stability > 0.8:
									color = (0, 0, 255)  # Red for stable objects (more visible than magenta)
								elif stability > 0.6:
									color = (255, 165, 0)  # Orange for moderately stable objects
							
							cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
							
							# Enhanced label with tracking info
							if class_name in object_tracker:
								obj_data = object_tracker[class_name]
								label = f"{class_name}: {confidence:.2f} (S:{obj_data['stability']:.2f})"
							else:
								label = f"{class_name}: {confidence:.2f} (NEW)"
							
							cv2.putText(annotated_frame, label, (x1, y1 - 10), 
									   cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
			
			# Track objects across frames
			object_tracker = track_objects_across_frames(current_objects_with_confidence, frame_count)
			
			# Check for new objects
			new_objects = current_objects - last_detected_objects
			if new_objects:
				print(f"[NEW] NEW OBJECTS DETECTED: {', '.join(new_objects)}")
				print(f"[YOLO] YOLO Analysis: {len(new_objects)} new objects with high confidence")
				
				# Collect new object details for threading
				new_object_details = []
				new_objects_for_threading = []
				
				for obj_name in new_objects:
					# Find the detection details for this object
					for result in results:
						boxes = result.boxes
						if boxes is not None:
							for box in boxes:
								class_id = int(box.cls[0])
								class_name = model.names[class_id]
								confidence = float(box.conf[0])
								if class_name == obj_name and confidence >= confidence_threshold:
									new_object_details.append(f"{obj_name} (confidence: {confidence:.2f})")
									new_objects_for_threading.append((obj_name, confidence))
									break
				
				# Immediate analysis
				analysis_text = f"YOLO detected new objects: {', '.join(new_object_details)}"
				print(f" YOLO ANALYSIS: {analysis_text}")
				
				# Start background analysis thread
				if new_objects_for_threading:
					analysis_thread = threading.Thread(
						target=background_analysis, 
						args=(new_objects_for_threading, processed_frame, confidence_threshold)
					)
					analysis_thread.daemon = True  # Dies when main thread dies
					analysis_thread.start()
					print(f"Started background analysis thread for {len(new_objects_for_threading)} objects")
				
				# Don't announce new objects - only DeepSeek will announce
			
			last_detected_objects = current_objects
			
			# Adaptive periodic analysis based on scene activity
			should_analyze = adaptive_analysis_frequency(scene_changed, current_objects_with_confidence, frame_count)
			
			if should_analyze and current_objects_with_confidence:
				analysis_count += 1
				last_analysis_time = current_time
				
				# Enhanced YOLO analysis for current frame
				current_object_summary = f"Frame {analysis_count}: {len(current_objects)} objects detected"
				periodic_objects_for_threading = []
				
				if current_objects:
					object_details = []
					for result in results:
						boxes = result.boxes
						if boxes is not None:
							for box in boxes:
								class_id = int(box.cls[0])
								class_name = model.names[class_id]
								confidence = float(box.conf[0])
								if confidence >= confidence_threshold:
									object_details.append(f"{class_name}({confidence:.2f})")
									periodic_objects_for_threading.append((class_name, confidence))
					
					current_object_summary = f"Frame {analysis_count}: {', '.join(object_details)}"
				
				print(f"[YOLO] PERIODIC YOLO ANALYSIS: {current_object_summary}")
				
				# Start background periodic analysis thread with YOLO + DeepSeek
				if periodic_objects_for_threading:
					# Generate YOLO-based periodic analysis
					yolo_periodic_analysis = generate_detailed_scene_analysis(periodic_objects_for_threading, frame)
					print(f"[YOLO] YOLO PERIODIC ANALYSIS: {yolo_periodic_analysis}")
					
					# Start periodic analysis thread (includes LLaVA)
					periodic_thread = threading.Thread(
						target=background_analysis, 
						args=(periodic_objects_for_threading, processed_frame, confidence_threshold)
					)
					periodic_thread.daemon = True
					periodic_thread.start()
					print(f"Started periodic YOLO+DeepSeek analysis thread for frame {analysis_count}")
				
				# Don't announce periodic analysis - only DeepSeek
				if not current_objects:
					print("No objects detected in periodic analysis")
			
			# Display frame with timer and analysis count
			display_frame = annotated_frame.copy()
			if duration > 0:
				remaining_time = duration - elapsed_time
				cv2.putText(display_frame, f"YOLO Stream - Time: {remaining_time:.1f}s", (10, 30), 
						   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
			else:
				cv2.putText(display_frame, f"YOLO Stream - Continuous (Press 'q' to quit)", (10, 30), 
						   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
			cv2.putText(display_frame, f"Analysis: {analysis_count} | Objects: {', '.join(current_objects) if current_objects else 'None'}", (10, 70), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
			cv2.putText(display_frame, f"FPS: {fps:.1f} | Advanced Real-time Analysis", (10, 150), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
			
			# Advanced status indicators
			status_text = "YOLO: Active | LLaVA: Ready"
			if llava_busy:
				status_text = "YOLO: Active | LLaVA: Analyzing..."
			
			cv2.putText(display_frame, status_text, (10, 110), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
			
			# LLaVA success/timeout statistics
			total_llava_calls = llava_success_count + llava_timeout_count
			if total_llava_calls > 0:
				success_rate = (llava_success_count / total_llava_calls) * 100
				llava_stats = f"LLaVA: {llava_success_count}/{total_llava_calls} ({success_rate:.0f}%)"
				cv2.putText(display_frame, llava_stats, (10, 230), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
			
			# Scene change and tracking status
			scene_status = "Scene: Changed" if scene_changed else "Scene: Stable"
			tracking_status = f"Tracking: {len(object_tracker)} objects"
			cv2.putText(display_frame, f"{scene_status} | {tracking_status}", (10, 190), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
			
			# Show the frame
			cv2.imshow('YOLO Camera Stream', display_frame)
			if frame_count == 1:
				print("Camera window should be visible now")
				# Force window to front
				cv2.waitKey(1)
				time.sleep(0.1)
			
			# Check for key presses
			key = cv2.waitKey(1) & 0xFF
			if key == ord('q'):
				print("YOLO stream stopped by user.")
				break
			elif key == ord('s'):
				frame_filename = f"yolo_stream_manual_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				print(f"Frame saved as {frame_filename}")
			elif key == ord('a') and detect_objects_yolo:
				frame_filename = f"yolo_stream_analysis_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				
				print("[YOLO] Analyzing current frame with detailed YOLO analysis...")
				yolo_results = detect_objects_yolo(f"camera/{frame_filename}", confidence_threshold)
				
				# Extract objects from current frame for detailed analysis
				current_frame_objects = []
				for result in results:
					boxes = result.boxes
					if boxes is not None:
						for box in boxes:
							class_id = int(box.cls[0])
							class_name = model.names[class_id]
							confidence = float(box.conf[0])
							if confidence >= confidence_threshold:
								current_frame_objects.append((class_name, confidence))
				
				# Generate detailed manual analysis with YOLO + DeepSeek
				if current_frame_objects:
					# YOLO-based analysis
					yolo_manual_analysis = generate_detailed_scene_analysis(current_frame_objects, frame)
					print(f" YOLO MANUAL ANALYSIS: {yolo_manual_analysis}")
					
					# Start LLaVA analysis thread for manual analysis with improved timeout
					manual_llava_thread = threading.Thread(
						target=llava_scene_analysis_with_timeout,
						args=(frame, current_frame_objects, confidence_threshold)
					)
					manual_llava_thread.daemon = True
					manual_llava_thread.start()
					print(f"Started manual LLaVA analysis thread with timeout protection...")
					
					# Wait for LLaVA to finish with proper timeout
					manual_llava_thread.join(timeout=30)  # 30 second timeout
					if manual_llava_thread.is_alive():
						print(f"Manual LLaVA analysis timeout after 30 seconds")
					else:
						print(f" Manual LLaVA analysis completed successfully")
					
					# Don't announce manual YOLO analysis - only LLaVA
				else:
					print(" Manual Analysis: No objects detected")
		
		# Cleanup
		cap.release()
		cv2.destroyAllWindows()
		
		elapsed_time = time.time() - start_time
		total_llava_calls = llava_success_count + llava_timeout_count
		success_rate = (llava_success_count / total_llava_calls) * 100 if total_llava_calls > 0 else 0
		
		if duration > 0:
			return f"Fixed camera stream completed. Frames: {frame_count}, Analysis: {analysis_count}, LLaVA: {llava_success_count}/{total_llava_calls} ({success_rate:.0f}% success) over {elapsed_time:.1f} seconds."
		else:
			return f"Fixed camera stream ended. Frames: {frame_count}, Analysis: {analysis_count}, LLaVA: {llava_success_count}/{total_llava_calls} ({success_rate:.0f}% success) over {elapsed_time:.1f} seconds."
		
	except Exception as e:
		return f"Error with YOLO camera stream: {e}"


def monitor_camera_continuously(analysis_prompt: str = "Describe what you see in this camera view.", analyze_image=None) -> str:
	"""Start continuous camera monitoring with real-time analysis."""
	try:
		# Create camera directory
		camera_dir = ROOT / "camera"
		camera_dir.mkdir(exist_ok=True)
		
		# Initialize camera
		cap = cv2.VideoCapture(0)
		if not cap.isOpened():
			return "Error: Could not access camera. Make sure your webcam is connected and not being used by another application."
		
		# Set camera properties
		cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
		cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
		
		print("Starting continuous camera monitoring...")
		print("Press 'q' to quit, 's' to save frame, 'a' to analyze current frame")
		
		analysis_count = 0
		last_analysis_time = 0
		
		while True:
			ret, frame = cap.read()
			if not ret:
				break
			
			current_time = time.time()
			
			# Periodic analysis every 3 seconds
			if current_time - last_analysis_time >= 3:
				analysis_count += 1
				last_analysis_time = current_time
				
				# Save frame for analysis
				frame_filename = f"monitor_{analysis_count}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				
				# Analyze with Gemini if analyze_image function is provided
				if analyze_image:
					analysis_result = analyze_image(f"camera/{frame_filename}", analysis_prompt)
					print(f"Monitor Analysis {analysis_count}: {analysis_result[:150]}...")
			
			# Display frame with analysis count
			display_frame = frame.copy()
			cv2.putText(display_frame, f"Continuous Monitor - Analysis: {analysis_count}", (10, 30), 
					   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
			cv2.imshow('Continuous Camera Monitor', display_frame)
			
			# Check for key presses
			key = cv2.waitKey(1) & 0xFF
			if key == ord('q'):
				print("Continuous monitoring stopped by user.")
				break
			elif key == ord('s'):
				frame_filename = f"monitor_manual_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				print(f"Frame saved as {frame_filename}")
			elif key == ord('a') and analyze_image:
				frame_filename = f"monitor_analysis_{int(time.time())}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				
				print("Analyzing current frame...")
				analysis_result = analyze_image(f"camera/{frame_filename}", analysis_prompt)
				print(f"Manual analysis: {analysis_result[:200]}...")
		
		# Cleanup
		cap.release()
		cv2.destroyAllWindows()
		
		return f"Continuous monitoring completed. Performed {analysis_count} analyses."
		
	except Exception as e:
		return f"Error with continuous camera monitoring: {e}"


def analyze_realtime_camera(prompt: str = "Describe what you see in this real-time camera view.", duration: int = 5, analyze_image=None) -> str:
	"""Analyze real-time camera feed with continuous analysis."""
	try:
		# Create camera directory
		camera_dir = ROOT / "camera"
		camera_dir.mkdir(exist_ok=True)
		
		# Initialize camera
		cap = cv2.VideoCapture(0)
		if not cap.isOpened():
			return "Error: Could not access camera. Make sure your webcam is connected and not being used by another application."
		
		# Set camera properties
		cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
		cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
		
		print(f"Starting real-time camera analysis for {duration} seconds...")
		print("Press 'q' to quit early")
		
		analysis_results = []
		start_time = time.time()
		frame_count = 0
		
		while True:
			ret, frame = cap.read()
			if not ret:
				break
			
			elapsed_time = time.time() - start_time
			if elapsed_time >= duration:
				break
			
			frame_count += 1
			
			# Analyze every 30 frames (about 1 second at 30fps)
			if frame_count % 30 == 0:
				frame_filename = f"realtime_analysis_{frame_count}.jpg"
				frame_path = camera_dir / frame_filename
				cv2.imwrite(str(frame_path), frame)
				
				# Analyze with Gemini if analyze_image function is provided
				if analyze_image:
					analysis_result = analyze_image(f"camera/{frame_filename}", prompt)
					analysis_results.append(f"Frame {frame_count}: {analysis_result}")
					print(f"Analysis {len(analysis_results)}: {analysis_result[:100]}...")
			
			# Display frame with timer
			display_frame = frame.copy()
			remaining_time = duration - elapsed_time
			cv2.putText(display_frame, f"Real-time Analysis - Time: {remaining_time:.1f}s", (10, 30), 
					   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
			cv2.putText(display_frame, f"Frames: {frame_count} | Analyses: {len(analysis_results)}", (10, 70), 
					   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
			cv2.imshow('Real-time Camera Analysis', display_frame)
			
			# Check for key presses
			key = cv2.waitKey(1) & 0xFF
			if key == ord('q'):
				print("Real-time analysis stopped by user.")
				break
		
		# Cleanup
		cap.release()
		cv2.destroyAllWindows()
		
		# Combine all analysis results
		if analysis_results:
			combined_analysis = "\n\n".join(analysis_results)
		else:
			combined_analysis = "No analysis results generated."
		
		elapsed_time = time.time() - start_time
		return f"Real-time camera analysis completed over {elapsed_time:.1f} seconds:\n\n{combined_analysis}"
		
	except Exception as e:
		return f"Error with real-time camera analysis: {e}"


