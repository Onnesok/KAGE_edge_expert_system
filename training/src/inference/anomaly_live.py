import cv2
import torch
import numpy as np
import argparse
import yaml
from pathlib import Path
from ultralytics import YOLO
from collections import deque
import sys
import time

# Add src to path
sys.path.append(str(Path(__file__).parent.parent.parent))
from src.features.feature_extractor import FeatureExtractor
from src.models.autoencoder import build_model
from src.utils.dataset import apply_normalization

class AnomalyDetector:
    def __init__(self, config_path, checkpoint_path, source=0, threshold_scale=1.0, stop_event=None):
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.stop_event = stop_event
        
        # Load Checkpoint
        print(f"Loading checkpoint: {checkpoint_path}")
        checkpoint = torch.load(checkpoint_path, map_location=self.device, weights_only=False)
        
        # Use config from checkpoint to ensure model matches trained architecture
        self.config = checkpoint['config']
        self.base_threshold = checkpoint['threshold']
        self.threshold_scale = threshold_scale
        self.threshold = self.base_threshold * threshold_scale
        self.norm_params = checkpoint['norm_params']
        
        # Build & Load Model
        self.model = build_model(self.config)
        self.model.load_state_dict(checkpoint['model_state_dict'])
        self.model.to(self.device)
        self.model.eval()
        
        # Initialize YOLO-Pose
        print("Loading YOLO-Pose...")
        self.yolo = YOLO("yolo11n-pose.pt")
        
        # Feature Extractor
        self.feature_extractor = FeatureExtractor(self.config)
        
        # Buffer for sliding window
        # FeatureExtractor calculates window/stride in frames based on config (seconds * fps)
        self.window_frames = self.feature_extractor.window_frames
        self.stride_frames = self.feature_extractor.stride_frames
        
        self.data_buffer = deque(maxlen=self.window_frames)
        
        # Smoothing to reduce false positives
        self.score_window = deque(maxlen=5)  # Smoothing window
        self.anomaly_hits = 0
        self.required_hits = 3  # Consecutive hits needed to trigger
        self.normal_hits = 0
        self.required_normal_hits = 3  # Consecutive hits needed to reset to normal
        self.anomaly_active = False
        self.no_person_frames = 0

        # Auto-calibration: Enable ONLY for live camera (source=0), not for video files
        self.use_auto_calibration = (source == 0)
        self.calibration_scores = deque(maxlen=60) if self.use_auto_calibration else None
        self.calibrated = not self.use_auto_calibration
        
        if self.use_auto_calibration:
            print(f"[Calibration] Auto-calibration enabled for live camera (will adapt threshold after 60 frames)")
        
        # Source
        self.source = source
        
    def run(self):
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            print(f"Error opening video source {self.source}")
            return
            
        print(f"Starting inference on source {self.source}...")
        print(f"Anomaly Threshold: {self.threshold:.4f} (base {self.base_threshold:.4f} x {self.threshold_scale})")
        print("Press 'q' to quit.")
        
        frame_idx = 0
        anomaly_score = 0.0
        is_anomaly = False
        anomaly_ever_detected = False
        
        # FPS calculation
        prev_time = time.time()
        
        while True:
            if self.stop_event is not None and self.stop_event.is_set():
                break
            ret, frame = cap.read()
            if not ret:
                break
                
            # YOLO Tracking
            results = self.yolo.track(frame, persist=True, verbose=False, classes=[0])
            
            tracks = []
            poses = []
            detections = []
            frame_detections = {'boxes': []}
            
            if results and results[0].boxes:
                # Process first person only for this demo (simplification)
                # In robust system, would handle multiple track IDs
                box = results[0].boxes[0]
                keypoints = results[0].keypoints
                
                track_id = int(box.id[0].cpu().numpy()) if box.id is not None else -1
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                
                # Visuals
                cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                
                # Data Collection
                if track_id != -1:
                    self.no_person_frames = 0
                    tracks.append({
                        'track_id': track_id,
                        'frame': frame_idx,
                        'bbox': [x1, y1, x2, y2],
                        'velocity': 0.0
                    })
                    
                    frame_detections['boxes'].append({
                        'bbox': [x1, y1, x2, y2], 
                        'confidence': float(box.conf)
                    })
                    
                    if keypoints is not None:
                        # Use normalized keypoints for feature extraction (match training)
                        kpts_xy = keypoints.xy[0].cpu().numpy()  # (17, 2) for drawing
                        kpts_xyn = keypoints.xyn[0].cpu().numpy()  # (17, 2) normalized
                        kpts_conf = keypoints.conf[0].cpu().numpy().reshape(-1, 1)  # (17, 1)
                        full_kpts = np.hstack((kpts_xyn, kpts_conf))
                        
                        poses.append({
                            'frame': frame_idx,
                            'track_id': track_id,
                            'keypoints': full_kpts.tolist()
                        })
                        
                        # Draw Skeleton
                        for kp in kpts_xy:
                            cv2.circle(frame, (int(kp[0]), int(kp[1])), 3, (255, 0, 0), -1)

            detections.append(frame_detections)
            if not frame_detections['boxes']:
                self.no_person_frames += 1
            
            # Buffer data
            frame_data = {
                'tracks': tracks,
                'poses': poses,
                'detections': detections,
                'metadata': {'video_id': 'live', 'fps': self.feature_extractor.fps, 'camera_id': 0, 'timestamp': 0}
            }
            self.data_buffer.append(frame_data)
            
            # Inference every 'stride' frames when buffer is full
            did_update_score = False
            if frame_idx % 30 == 0:
                print(f"[Debug] Frame {frame_idx}: Buffer={len(self.data_buffer)}/{self.window_frames}, Stride check={frame_idx % self.stride_frames}")
            
            if len(self.data_buffer) == self.window_frames and frame_idx % self.stride_frames == 0:
                # Get the earliest frame index in buffer (find first track/pose with valid frame)
                buffer_start_frame = None
                for f in self.data_buffer:
                    if f['tracks']:
                        buffer_start_frame = f['tracks'][0]['frame']
                        break
                    elif f['poses']:
                        buffer_start_frame = f['poses'][0]['frame']
                        break
                
                if buffer_start_frame is None:
                    # No tracks/poses in entire buffer, skip inference
                    print(f"[Warning] Buffer has no tracks/poses at frame {frame_idx}")
                    continue
                
                # Aggregate buffer with RELATIVE frame indices (0 to window_frames)
                agg_tracks = []
                for f in self.data_buffer:
                    for t in f['tracks']:
                        t_copy = t.copy()
                        t_copy['frame'] = t['frame'] - buffer_start_frame
                        agg_tracks.append(t_copy)
                
                agg_poses = []
                for f in self.data_buffer:
                    for p in f['poses']:
                        p_copy = p.copy()
                        p_copy['frame'] = p['frame'] - buffer_start_frame
                        agg_poses.append(p_copy)
                
                agg_data = {
                    'tracks': agg_tracks,
                    'poses': agg_poses,
                    'detections': [d for f in self.data_buffer for d in f['detections']],
                    'metadata': {'video_id': 'live', 'fps': self.feature_extractor.fps, 'camera_id': 0, 'timestamp': 0}
                }
                
                # Extract Window Feature
                # We need to adapt extract_windows to work on a single buffer or direct extract
                # For simplicity, let's call extract_features directly if possible or make a dummy call
                # Re-using the class method which expects full video dict might be tricky.
                # Let's rely on the fact that extract_windows breaks it down.
                
                try:
                    windows = self.feature_extractor.extract_windows(agg_data)
                    if not windows:
                        print(f"[Warning] No windows extracted at frame {frame_idx}")
                        continue
                    if windows:
                        # Take the latest window (should be 1)
                        feat_vector = windows[-1]['features']
                        print(f"[Debug] Extracted {len(windows)} windows, using window with {len(feat_vector)} features")
                        
                        # Normalize
                        feat_norm = apply_normalization(
                            np.array([feat_vector]), 
                            self.norm_params['mean'], 
                            self.norm_params['std']
                        )
                        feat_tensor = torch.FloatTensor(feat_norm).to(self.device)
                        
                        # Model Predict
                        with torch.no_grad():
                            score = self.model.compute_anomaly_score(feat_tensor)
                            anomaly_score = score.item()
                            
                            # Auto-calibration phase for live camera
                            if self.use_auto_calibration and not self.calibrated:
                                self.calibration_scores.append(anomaly_score)
                                if len(self.calibration_scores) >= 60:
                                    cal_mean = np.mean(self.calibration_scores)
                                    cal_std = np.std(self.calibration_scores)
                                    adaptive_threshold = cal_mean + 3.0 * cal_std
                                    if adaptive_threshold > self.threshold:
                                        old_thresh = self.threshold
                                        self.threshold = adaptive_threshold
                                        print(f"[Calibration] Adjusted threshold: {old_thresh:.4f} ΓåÆ {self.threshold:.4f} (mean={cal_mean:.4f}, std={cal_std:.4f})")
                                    self.calibrated = True
                            
                            self.score_window.append(anomaly_score)
                            smoothed_score = float(np.mean(self.score_window))
                            
                            # Debug: Print feature stats every 30 frames
                            if frame_idx % 30 == 0:
                                print(f"[Debug] Raw score: {anomaly_score:.4f}, Smoothed: {smoothed_score:.4f}, Threshold: {self.threshold:.4f}")
                                print(f"[Debug] Features BEFORE norm: [{feat_vector.min():.3f}, {feat_vector.max():.3f}], mean: {feat_vector.mean():.3f}")
                                print(f"[Debug] Features AFTER norm: [{feat_norm.min():.3f}, {feat_norm.max():.3f}], mean: {feat_norm.mean():.3f}")
                            
                            high_threshold = self.threshold
                            if smoothed_score > high_threshold:
                                self.anomaly_hits += 1
                                self.normal_hits = 0
                            else:
                                self.normal_hits += 1
                                self.anomaly_hits = 0

                            if not self.anomaly_active and self.anomaly_hits >= self.required_hits:
                                self.anomaly_active = True
                                anomaly_ever_detected = True
                                print(f"[ALERT] Anomaly triggered! Score: {smoothed_score:.4f} > {self.threshold:.4f}")
                            elif self.anomaly_active and self.normal_hits >= self.required_normal_hits:
                                self.anomaly_active = False
                                print(f"[RESET] Back to normal. Score: {smoothed_score:.4f} < {self.threshold:.4f}")

                            is_anomaly = self.anomaly_active
                            did_update_score = True
                except Exception as e:
                    import traceback
                    print(f"[ERROR] Inference error at frame {frame_idx}: {e}")
                    traceback.print_exc()
                    continue

            # If no score update (e.g., no valid windows/person), allow decay to normal
            if not did_update_score and self.no_person_frames >= self.window_frames:
                self.normal_hits += 1
                if self.normal_hits >= self.required_normal_hits:
                    self.anomaly_active = False
                is_anomaly = self.anomaly_active

            # Display Status
            color = (0, 0, 255) if is_anomaly else (0, 255, 0)
            status_text = "ANOMALY DETECTED" if is_anomaly else "NORMAL"
            
            cv2.putText(frame, f"Status: {status_text}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
            smoothed_display = np.mean(self.score_window) if self.score_window else anomaly_score
            cv2.putText(frame, f"Score: {smoothed_display:.4f} (Thresh: {self.threshold:.4f})", (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            
            # FPS
            curr_time = time.time()
            fps = 1 / (curr_time - prev_time)
            prev_time = curr_time
            cv2.putText(frame, f"FPS: {fps:.1f}", (10, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

            cv2.imshow('Thesis Anomaly Detection', frame)
            
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q') or (self.stop_event and self.stop_event.is_set()):
                print(f"[Exit] Stopping detection at frame {frame_idx}")
                break
                
            frame_idx += 1
            
        print(f"[Complete] Detection loop ended after {frame_idx} frames")
        cap.release()
        cv2.destroyAllWindows()
        
        return anomaly_ever_detected
    
    def run_headless(self):
        """
        Run detection without GUI (for batch processing).
        Returns True if anomaly was detected at any point, False otherwise.
        """
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            print(f"Error: Could not open video source {self.source}")
            return False
        
        frame_idx = 0
        anomaly_ever_detected = False
        
        while cap.isOpened():
            if self.stop_event and self.stop_event.is_set():
                break
            
            ret, frame = cap.read()
            if not ret:
                break
            
            # YOLO Detection
            results = self.yolo.track(frame, persist=True, verbose=False)
            
            # Extract data
            tracks = []
            poses = []
            detections = []
            frame_detections = {'boxes': [], 'scores': [], 'classes': []}
            
            for result in results:
                if result.boxes is not None and len(result.boxes) > 0:
                    for box_idx, box in enumerate(result.boxes):
                        bbox = box.xyxy[0].cpu().numpy()
                        conf = float(box.conf[0])
                        cls = int(box.cls[0])
                        track_id = int(box.id[0]) if box.id is not None else frame_idx * 1000 + box_idx
                        
                        tracks.append({
                            'frame': frame_idx,
                            'track_id': track_id,
                            'bbox': bbox.tolist(),
                            'confidence': conf
                        })
                        
                        frame_detections['boxes'].append(bbox.tolist())
                        frame_detections['scores'].append(conf)
                        frame_detections['classes'].append(cls)
                
                if result.keypoints is not None and len(result.keypoints) > 0:
                    for kp_idx, keypoints in enumerate(result.keypoints):
                        track_id = int(result.boxes[kp_idx].id[0]) if result.boxes[kp_idx].id is not None else frame_idx * 1000 + kp_idx
                        kpts_xyn = keypoints.xyn[0].cpu().numpy()
                        kpts_conf = keypoints.conf[0].cpu().numpy().reshape(-1, 1)
                        full_kpts = np.hstack((kpts_xyn, kpts_conf))
                        
                        poses.append({
                            'frame': frame_idx,
                            'track_id': track_id,
                            'keypoints': full_kpts.tolist()
                        })
            
            detections.append(frame_detections)
            if not frame_detections['boxes']:
                self.no_person_frames += 1
            
            # Buffer data
            frame_data = {
                'tracks': tracks,
                'poses': poses,
                'detections': detections,
                'metadata': {'video_id': 'batch', 'fps': self.feature_extractor.fps, 'camera_id': 0, 'timestamp': 0}
            }
            self.data_buffer.append(frame_data)
            
            # Inference
            did_update_score = False
            if len(self.data_buffer) == self.window_frames and frame_idx % self.stride_frames == 0:
                buffer_start_frame = None
                for f in self.data_buffer:
                    if f['tracks']:
                        buffer_start_frame = f['tracks'][0]['frame']
                        break
                    elif f['poses']:
                        buffer_start_frame = f['poses'][0]['frame']
                        break
                
                if buffer_start_frame is None:
                    continue
                
                agg_tracks = []
                for f in self.data_buffer:
                    for t in f['tracks']:
                        t_copy = t.copy()
                        t_copy['frame'] = t['frame'] - buffer_start_frame
                        agg_tracks.append(t_copy)
                
                agg_poses = []
                for f in self.data_buffer:
                    for p in f['poses']:
                        p_copy = p.copy()
                        p_copy['frame'] = p['frame'] - buffer_start_frame
                        agg_poses.append(p_copy)
                
                agg_data = {
                    'tracks': agg_tracks,
                    'poses': agg_poses,
                    'detections': [d for f in self.data_buffer for d in f['detections']],
                    'metadata': {'video_id': 'batch', 'fps': self.feature_extractor.fps, 'camera_id': 0, 'timestamp': 0}
                }
                
                try:
                    windows = self.feature_extractor.extract_windows(agg_data)
                    if not windows:
                        continue
                    
                    feat_vector = windows[-1]['features']
                    feat_norm = apply_normalization(
                        np.array([feat_vector]), 
                        self.norm_params['mean'], 
                        self.norm_params['std']
                    )
                    feat_tensor = torch.FloatTensor(feat_norm).to(self.device)
                    
                    with torch.no_grad():
                        score = self.model.compute_anomaly_score(feat_tensor)
                        anomaly_score = score.item()
                        
                        self.score_window.append(anomaly_score)
                        smoothed_score = float(np.mean(self.score_window))
                        
                        if smoothed_score > self.threshold:
                            self.anomaly_hits += 1
                            self.normal_hits = 0
                        else:
                            self.normal_hits += 1
                            self.anomaly_hits = 0
                        
                        if not self.anomaly_active and self.anomaly_hits >= self.required_hits:
                            self.anomaly_active = True
                            anomaly_ever_detected = True
                        elif self.anomaly_active and self.normal_hits >= self.required_normal_hits:
                            self.anomaly_active = False
                        
                        did_update_score = True
                
                except Exception as e:
                    continue
            
            if not did_update_score and self.no_person_frames >= self.window_frames:
                self.normal_hits += 1
                if self.normal_hits >= self.required_normal_hits:
                    self.anomaly_active = False
            
            frame_idx += 1
        
        cap.release()
        return anomaly_ever_detected

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=str, default='config/anomaly_config.yaml')
    parser.add_argument('--checkpoint', type=str, default='models/checkpoints/best_model.pth')
    parser.add_argument('--source', type=str, default='0', help='Video source (0 for webcam, or path to file)')
    parser.add_argument('--threshold_scale', type=float, default=0.8, help='Multiplier for anomaly threshold (lower = more sensitive)')
    args = parser.parse_args()
    
    # Handle numeric source for webcam
    source = int(args.source) if args.source.isdigit() else args.source
    
    detector = AnomalyDetector(args.config, args.checkpoint, source, args.threshold_scale)
    detector.run()
