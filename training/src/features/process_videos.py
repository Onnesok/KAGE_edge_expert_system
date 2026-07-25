"""
Convert raw videos into per-window sequence features.

Pipeline per video:
    1. Run YOLO11-pose with tracking (persist=True) to get per-frame
       person boxes, track IDs, and 17 keypoints.
    2. Compute per-frame velocity for each track from consecutive bbox
       centres (normalised by the frame diagonal so it is resolution
       independent).  NOTE: the previous pipeline stored velocity = 0.0,
       which silently disabled every kinematic feature.
    3. Slide windows and build (seq_len, feature_dim) sequences.
    4. Save to data/processed/<video_id>.pkl

Usage:
    python -m src.features.process_videos --config config/temporal_config.yaml
"""

import argparse
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
import yaml
from tqdm import tqdm
from ultralytics import YOLO

sys.path.append(str(Path(__file__).resolve().parents[2]))
from src.features.feature_extractor import FeatureExtractor  # noqa: E402


def load_config(config_path):
    with open(config_path, 'r') as fh:
        return yaml.safe_load(fh)


def _load_object_detector(obj_cfg, device):
    """Load an open-vocabulary detector (YOLOE / YOLO-World). Returns
    (model, classes, conf) or (None, [], 0.0) when disabled/unavailable.

    Two modes:
    - prompt_free: detect EVERYTHING in the room using YOLOE's built-in
      vocabulary (~4.5k classes); no class list required.
    - prompted: restrict detection to the configured ``classes`` list.
    """
    if not obj_cfg or not obj_cfg.get('enabled', False):
        return None, [], 0.0
    conf = float(obj_cfg.get('confidence', 0.1))
    classes = [str(c) for c in obj_cfg.get('classes', []) if str(c).strip()]
    prompt_free = bool(obj_cfg.get('prompt_free', False)) or not classes

    if prompt_free:
        # Prompt-free variant detects every object it knows out of the box.
        model_path = obj_cfg.get('model_prompt_free', 'yoloe-11s-seg-pf.pt')
        print(f"Loading prompt-free object detector {model_path} "
              f"(detects all known objects in the room)")
        try:
            obj_model = YOLO(model_path)
        except Exception as exc:
            print(f"Could not load {model_path} ({exc}); object detection OFF.")
            return None, [], 0.0
        obj_model.to(device)
        # [] => labels are resolved per-frame from the model's own names.
        return obj_model, [], conf

    model_path = obj_cfg.get('model', 'yoloe-11s-seg.pt')
    print(f"Loading open-vocab object detector {model_path} for classes: "
          f"{classes}")
    try:
        obj_model = YOLO(model_path)
    except Exception as exc:
        print(f"Could not load {model_path} ({exc}); object detection OFF.")
        return None, [], 0.0
    # YOLOE needs text-prompt embeddings; YOLO-World accepts names directly.
    try:
        obj_model.set_classes(classes, obj_model.get_text_pe(classes))
    except Exception:
        try:
            obj_model.set_classes(classes)
        except Exception as exc:
            print(f"set_classes failed ({exc}); object detection OFF.")
            return None, [], 0.0
    obj_model.to(device)
    return obj_model, classes, conf


def process_videos(config_path="config/temporal_config.yaml", overwrite=False,
                   categories=None):
    config = load_config(config_path)

    raw_dirs = config['data'].get('raw_dirs', ["data/raw"])
    processed_dir = Path(config['data']['processed_dir'])
    processed_dir.mkdir(parents=True, exist_ok=True)

    # Use the GPU for pose extraction when available (falls back to CPU).
    want = str(config.get('device', 'cuda'))
    device = want if (want.startswith('cuda') and torch.cuda.is_available()) \
        else 'cpu'
    print(f"Loading YOLO11-pose model on device={device}...")
    try:
        model = YOLO("yolo11n-pose.pt")
    except Exception as exc:  # pragma: no cover - fallback path
        print(f"yolo11n-pose.pt failed ({exc}); trying yolov8n-pose.pt")
        model = YOLO("yolov8n-pose.pt")
    model.to(device)

    obj_model, obj_classes, obj_conf = _load_object_detector(
        config['features'].get('object_detection', {}), device)
    obj_every = max(1, int(
        config['features'].get('object_detection', {})
        .get('detect_every_n_frames', 1)))

    extractor = FeatureExtractor(config)

    video_files = []
    for raw_dir in raw_dirs:
        p = Path(raw_dir)
        if p.exists():
            video_files.extend(sorted(p.rglob("*.mp4")))
        else:
            print(f"Warning: {p} does not exist.")

    # Optional: only process specific categories (saves GPU when you want to
    # train just a couple of types). A video's category is its grandparent
    # folder name (Thesis_dataset/<participant>/<category>/<Normal|Anomaly>/).
    if categories:
        from src.data.organize_dataset import _canonical_category
        keep = {_canonical_category(c) for c in categories}
        before = len(video_files)
        video_files = [v for v in video_files
                       if _canonical_category(v.parent.parent.name) in keep]
        print(f"Category filter {sorted(keep)}: kept {len(video_files)} of "
              f"{before} videos.")

    print(f"Found {len(video_files)} videos. Feature dim/timestep = "
          f"{extractor.get_feature_dim()}, seq_len = {extractor.seq_len}")

    n_done = 0
    for video_path in tqdm(video_files, desc="Processing videos"):
        try:
            if process_single_video(video_path, processed_dir, model,
                                     extractor, overwrite, device,
                                     obj_model, obj_classes, obj_conf,
                                     obj_every):
                n_done += 1
        except Exception as exc:  # pragma: no cover
            print(f"Error processing {video_path}: {exc}")
    print(f"Done. Wrote/updated {n_done} feature files in {processed_dir}.")


def process_single_video(video_path, processed_dir, model, extractor,
                         overwrite=False, device='cpu',
                         obj_model=None, obj_classes=None, obj_conf=0.1,
                         obj_every=1):
    video_id = video_path.stem
    out_path = processed_dir / f"{video_id}.pkl"
    if out_path.exists() and not overwrite:
        return False

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"Could not open {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or extractor.fps
    width = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920
    height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1080
    diag = float(np.hypot(width, height)) or 1.0

    # Optical-flow setup: work on a downscaled grayscale frame for speed.
    use_flow = extractor.extract_flow
    flow_w = int(extractor.flow_downscale_width)
    flow_h = max(1, int(round(height * flow_w / max(1.0, width))))
    flow_diag = float(np.hypot(flow_w, flow_h)) or 1.0
    prev_gray = None

    detections, tracks, poses, flow = [], [], [], []
    prev_center = {}  # track_id -> (cx, cy) from previous frame
    last_obj_boxes = []  # object boxes reused between detector runs
    frame_idx = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        results = model.track(frame, persist=True, verbose=False,
                               device=device)
        frame_det = {'boxes': []}
        person_boxes = []  # bboxes (orig coords) for flow masking

        if results and results[0].boxes is not None:
            boxes = results[0].boxes
            keypoints = results[0].keypoints
            for i, box in enumerate(boxes):
                cls = int(box.cls[0].cpu().numpy())
                if cls != 0:  # keep persons only
                    continue
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().tolist()
                conf = float(box.conf[0].cpu().numpy())
                track_id = (int(box.id[0].cpu().numpy())
                            if box.id is not None else -1)

                frame_det['boxes'].append({
                    'bbox': [x1, y1, x2, y2],
                    'class': 'person',
                    'confidence': conf,
                    'track_id': track_id,
                })
                person_boxes.append([x1, y1, x2, y2])

                if track_id != -1:
                    cx = (x1 + x2) / 2.0
                    cy = (y1 + y2) / 2.0
                    if track_id in prev_center:
                        px, py = prev_center[track_id]
                        velocity = float(np.hypot(cx - px, cy - py) / diag)
                    else:
                        velocity = 0.0
                    prev_center[track_id] = (cx, cy)
                    tracks.append({
                        'track_id': track_id,
                        'frame': frame_idx,
                        'bbox': [x1, y1, x2, y2],
                        'velocity': velocity,
                    })

                if (keypoints is not None and keypoints.conf is not None
                        and i < len(keypoints.xyn)):
                    kpt_xyn = keypoints.xyn[i].cpu().numpy()        # (17,2)
                    kpt_conf = keypoints.conf[i].cpu().numpy().reshape(-1, 1)
                    full = np.hstack((kpt_xyn, kpt_conf))           # (17,3)
                    poses.append({
                        'frame': frame_idx,
                        'track_id': track_id,
                        'keypoints': full.tolist(),
                    })

        # Second pass: open-vocabulary household-object detection.
        # These boxes get a non-'person' class so the interaction features
        # can measure object presence / engagement / abandonment. They are
        # NOT added to person_boxes (optical flow stays person-only).
        # To save time the detector runs only every `obj_every` frames;
        # in between we reuse the most recent boxes (objects barely move).
        if obj_model is not None:
            if frame_idx % obj_every == 0:
                ores = obj_model.predict(frame, conf=obj_conf, verbose=False,
                                         device=device)
                new_boxes = []
                if ores and ores[0].boxes is not None:
                    ob = ores[0].boxes
                    onames = ores[0].names
                    for j in range(len(ob)):
                        ocls = int(ob.cls[j].cpu().numpy())
                        if isinstance(onames, dict):
                            label = onames.get(ocls, str(ocls))
                        elif obj_classes and ocls < len(obj_classes):
                            label = obj_classes[ocls]
                        else:
                            label = str(ocls)
                        ox1, oy1, ox2, oy2 = ob.xyxy[j].cpu().numpy().tolist()
                        oconf = float(ob.conf[j].cpu().numpy())
                        new_boxes.append({
                            'bbox': [ox1, oy1, ox2, oy2],
                            'class': label,
                            'confidence': oconf,
                            'track_id': -1,
                        })
                last_obj_boxes = new_boxes
            # Append (a copy of) the most recent object boxes to this frame.
            for b in last_obj_boxes:
                frame_det['boxes'].append(dict(b))

        detections.append(frame_det)

        # Dense optical flow (Farneback) restricted to person regions.
        if use_flow:
            gray = cv2.cvtColor(
                cv2.resize(frame, (flow_w, flow_h)), cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                flow_uv = cv2.calcOpticalFlowFarneback(
                    prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                mag = np.sqrt(flow_uv[..., 0] ** 2 + flow_uv[..., 1] ** 2)
                sx, sy = flow_w / max(1.0, width), flow_h / max(1.0, height)
                vals = []
                for (bx1, by1, bx2, by2) in person_boxes:
                    rx1 = max(0, int(bx1 * sx)); ry1 = max(0, int(by1 * sy))
                    rx2 = min(flow_w, int(bx2 * sx))
                    ry2 = min(flow_h, int(by2 * sy))
                    if rx2 > rx1 and ry2 > ry1:
                        vals.append(mag[ry1:ry2, rx1:rx2].ravel())
                if vals:
                    region = np.concatenate(vals) / flow_diag
                    flow.append({
                        'frame': frame_idx,
                        'flow_mean': float(region.mean()),
                        'flow_max': float(region.max()),
                        'flow_std': float(region.std()),
                    })
            prev_gray = gray

        frame_idx += 1

    cap.release()

    video_data = {
        'detections': detections,
        'tracks': tracks,
        'poses': poses,
        'flow': flow,
        'metadata': {
            'video_id': video_id,
            'fps': fps,
            'frame_width': width,
            'frame_height': height,
            'timestamp': 0,
            'camera_id': 0,
        },
    }

    windows = extractor.extract_windows(video_data)
    with open(out_path, 'wb') as fh:
        pickle.dump({
            'video_id': video_id,
            'feature_names': extractor.get_feature_names(),
            'seq_len': extractor.seq_len,
            'windows': windows,
        }, fh)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=str,
                        default="config/temporal_config.yaml")
    parser.add_argument("--overwrite", action="store_true",
                        help="Reprocess videos even if a .pkl already exists")
    parser.add_argument("--categories", nargs="*", default=None,
                        help="Only process these category folders "
                             "(e.g. book_abandonment motion_freeze). "
                             "Omit to process everything.")
    args = parser.parse_args()
    process_videos(args.config, overwrite=args.overwrite,
                   categories=args.categories)
