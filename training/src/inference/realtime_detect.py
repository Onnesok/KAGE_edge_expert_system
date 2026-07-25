"""
BiLSTM (temporal) anomaly detection — offline video CLI + live camera/video window.

Usage (offline):
    python -m src.inference.realtime_detect \\
        --config config/temporal_config.yaml \\
        --video path/to/video.mp4

Live use goes through tools.anomaly_detection → AnomalyDetector.run().
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
import torch
import yaml

sys.path.append(str(Path(__file__).resolve().parents[2]))
from src.features.feature_extractor import FeatureExtractor  # noqa: E402
from src.models.temporal_model import build_model  # noqa: E402
from src.utils.dataset import normalize_features  # noqa: E402
from ultralytics import YOLO  # noqa: E402


def _load_yolo_pose():
    try:
        return YOLO("yolo11n-pose.pt")
    except Exception:
        return YOLO("yolov8n-pose.pt")


def _extract_video_data(video_path, extractor):
    """Full-pass YOLO-pose + tracking + optional optical flow (offline)."""
    model = _load_yolo_pose()
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"Could not open {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or extractor.fps
    width = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920
    height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1080
    diag = float(np.hypot(width, height)) or 1.0

    use_flow = extractor.extract_flow
    flow_w = int(extractor.flow_downscale_width)
    flow_h = max(1, int(round(height * flow_w / max(1.0, width))))
    flow_diag = float(np.hypot(flow_w, flow_h)) or 1.0
    prev_gray = None

    detections, tracks, poses, flow = [], [], [], []
    prev_center = {}
    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame_det, person_boxes, frame_tracks, frame_poses, prev_center = (
            _pose_frame(model, frame, frame_idx, prev_center, diag)
        )
        detections.append(frame_det)
        tracks.extend(frame_tracks)
        poses.extend(frame_poses)

        if use_flow:
            gray = cv2.cvtColor(
                cv2.resize(frame, (flow_w, flow_h)), cv2.COLOR_BGR2GRAY
            )
            flow_entry = _flow_entry(
                prev_gray, gray, person_boxes, flow_w, flow_h,
                width, height, flow_diag, frame_idx,
            )
            if flow_entry:
                flow.append(flow_entry)
            prev_gray = gray

        frame_idx += 1
    cap.release()

    return {
        "detections": detections,
        "tracks": tracks,
        "poses": poses,
        "flow": flow,
        "metadata": {
            "video_id": Path(video_path).stem,
            "fps": fps,
            "frame_width": width,
            "frame_height": height,
            "timestamp": 0,
            "camera_id": 0,
        },
    }


def _pose_frame(model, frame, frame_idx, prev_center, diag):
    results = model.track(frame, persist=True, verbose=False)
    frame_det = {"boxes": []}
    person_boxes = []
    frame_tracks = []
    frame_poses = []
    if results and results[0].boxes is not None:
        boxes = results[0].boxes
        keypoints = results[0].keypoints
        for i, box in enumerate(boxes):
            if int(box.cls[0].cpu().numpy()) != 0:
                continue
            x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().tolist()
            tid = int(box.id[0].cpu().numpy()) if box.id is not None else -1
            frame_det["boxes"].append(
                {
                    "bbox": [x1, y1, x2, y2],
                    "class": "person",
                    "confidence": float(box.conf[0].cpu().numpy()),
                    "track_id": tid,
                }
            )
            person_boxes.append([x1, y1, x2, y2])
            if tid != -1:
                cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                v = 0.0
                if tid in prev_center:
                    px, py = prev_center[tid]
                    v = float(np.hypot(cx - px, cy - py) / diag)
                prev_center[tid] = (cx, cy)
                frame_tracks.append(
                    {
                        "track_id": tid,
                        "frame": frame_idx,
                        "bbox": [x1, y1, x2, y2],
                        "velocity": v,
                    }
                )
            if (
                keypoints is not None
                and keypoints.conf is not None
                and i < len(keypoints.xyn)
            ):
                kp = np.hstack(
                    (
                        keypoints.xyn[i].cpu().numpy(),
                        keypoints.conf[i].cpu().numpy().reshape(-1, 1),
                    )
                )
                frame_poses.append(
                    {
                        "frame": frame_idx,
                        "track_id": tid,
                        "keypoints": kp.tolist(),
                    }
                )
    return frame_det, person_boxes, frame_tracks, frame_poses, prev_center


def _flow_entry(
    prev_gray, gray, person_boxes, flow_w, flow_h, width, height, flow_diag, frame_idx
):
    if prev_gray is None:
        return None
    flow_uv = cv2.calcOpticalFlowFarneback(
        prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0
    )
    mag = np.sqrt(flow_uv[..., 0] ** 2 + flow_uv[..., 1] ** 2)
    sx, sy = flow_w / max(1.0, width), flow_h / max(1.0, height)
    vals = []
    for bx1, by1, bx2, by2 in person_boxes:
        rx1 = max(0, int(bx1 * sx))
        ry1 = max(0, int(by1 * sy))
        rx2 = min(flow_w, int(bx2 * sx))
        ry2 = min(flow_h, int(by2 * sy))
        if rx2 > rx1 and ry2 > ry1:
            vals.append(mag[ry1:ry2, rx1:rx2].ravel())
    if not vals:
        return None
    region = np.concatenate(vals) / flow_diag
    return {
        "frame": frame_idx,
        "flow_mean": float(region.mean()),
        "flow_max": float(region.max()),
        "flow_std": float(region.std()),
    }


def detect(config_path, video_path):
    """Offline per-window BiLSTM scoring for a video file."""
    with open(config_path, "r") as fh:
        config = yaml.safe_load(fh)
    device = torch.device(
        config["device"] if torch.cuda.is_available() else "cpu"
    )

    ckpt_path = Path(config["checkpoint"]["save_dir"]) / "best_model.pth"
    if not ckpt_path.is_absolute():
        ckpt_path = Path(__file__).resolve().parents[2] / ckpt_path
    if not ckpt_path.exists():
        raise FileNotFoundError(
            f"No BiLSTM checkpoint at {ckpt_path}. "
            "Copy best_model.pth into training/experiments/checkpoints_temporal/"
        )
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    threshold = ckpt.get("threshold", 0.5)
    mean = np.asarray(ckpt["norm_params"]["mean"], dtype=np.float32)
    std = np.asarray(ckpt["norm_params"]["std"], dtype=np.float32)

    # Prefer architecture stored with the checkpoint when present.
    if isinstance(ckpt.get("config"), dict):
        config = ckpt["config"]

    extractor = FeatureExtractor(config)
    video_data = _extract_video_data(video_path, extractor)
    windows = extractor.extract_windows(video_data)
    if not windows:
        print("No windows with a detected person; nothing to score.")
        return

    seqs = np.stack([w["sequence"] for w in windows]).astype(np.float32)
    seqs, _, _ = normalize_features(seqs, mean, std)

    config["model"]["input_dim"] = seqs.shape[-1]
    model = build_model(config).to(device)
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()

    with torch.no_grad():
        scores = model.compute_anomaly_score(
            torch.as_tensor(seqs, dtype=torch.float32).to(device)
        ).cpu().numpy()

    print(f"\nVideo: {Path(video_path).name}   threshold={threshold:.3f}")
    print(f"{'start':>8} {'end':>8} {'score':>8}  flag")
    n_anom = 0
    for w, s in zip(windows, scores):
        flag = "ANOMALY" if s >= threshold else ""
        if flag:
            n_anom += 1
        print(f"{w['start_time']:8.1f} {w['end_time']:8.1f} {s:8.3f}  {flag}")
    print(
        f"\n{n_anom}/{len(windows)} windows flagged. "
        f"Video mean score = {scores.mean():.3f} "
        f"-> {'ANOMALY' if scores.mean() >= threshold else 'NORMAL'}"
    )


class AnomalyDetector:
    """Live BiLSTM anomaly monitor for webcam index or video path."""

    def __init__(
        self,
        config_path: str,
        checkpoint_path: str,
        source: int | str = 0,
        threshold_scale: float = 1.0,
        stop_event=None,
    ):
        self.stop_event = stop_event
        self.source = int(source) if str(source).isdigit() else source
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        ckpt_path = Path(checkpoint_path)
        if not ckpt_path.exists():
            raise FileNotFoundError(f"BiLSTM checkpoint not found: {ckpt_path}")

        print(f"[BiLSTM] Loading checkpoint: {ckpt_path}")
        ckpt = torch.load(ckpt_path, map_location=self.device, weights_only=False)
        model_type = ((ckpt.get("config") or {}).get("model") or {}).get("type")
        if model_type and model_type != "lstm":
            raise ValueError(
                f"Checkpoint model type is '{model_type}', expected 'lstm' (BiLSTM). "
                "Place the temporal best_model.pth under "
                "training/experiments/checkpoints_temporal/"
            )

        if isinstance(ckpt.get("config"), dict):
            self.config = ckpt["config"]
        else:
            with open(config_path, "r") as fh:
                self.config = yaml.safe_load(fh)

        self.base_threshold = float(ckpt.get("threshold", 0.5))
        self.threshold = self.base_threshold * float(threshold_scale)
        self.mean = np.asarray(ckpt["norm_params"]["mean"], dtype=np.float32)
        self.std = np.asarray(ckpt["norm_params"]["std"], dtype=np.float32)

        print("[BiLSTM] Loading YOLO-Pose…")
        self.yolo = _load_yolo_pose()
        self.extractor = FeatureExtractor(self.config)

        input_dim = self.config.get("model", {}).get("input_dim")
        if not input_dim:
            input_dim = self.extractor.get_feature_dim()
            self.config["model"]["input_dim"] = input_dim

        self.model = build_model(self.config).to(self.device)
        self.model.load_state_dict(ckpt["model_state_dict"])
        self.model.eval()

        self.window_frames = self.extractor.window_frames
        self.stride_frames = self.extractor.stride_frames
        self.detections: list[dict] = []
        self.tracks: list[dict] = []
        self.poses: list[dict] = []
        self.flow: list[dict] = []
        self.prev_center: dict = {}
        self.prev_gray = None
        self.frame_idx = 0
        self.last_score_frame = -10**9
        self.score = 0.0
        self.anomaly_active = False
        self.score_hist: deque = deque(maxlen=5)

        print(
            f"[BiLSTM] Ready · threshold={self.threshold:.3f} "
            f"(base={self.base_threshold:.3f} × {threshold_scale}) · "
            f"window={self.window_frames} frames · dim={input_dim}"
        )

    def _remap_buffer(self, width: float, height: float, fps: float) -> dict[str, Any]:
        """Keep a bounded frame buffer and remap frame indices to 0..N-1."""
        keep = self.window_frames * 3
        if len(self.detections) > keep:
            drop = len(self.detections) - keep
            self.detections = self.detections[drop:]
            first_abs = self.frame_idx - len(self.detections) + 1
            self.tracks = [t for t in self.tracks if t["frame"] >= first_abs]
            self.poses = [p for p in self.poses if p["frame"] >= first_abs]
            self.flow = [f for f in self.flow if f["frame"] >= first_abs]

        first_abs = self.frame_idx - len(self.detections) + 1

        def _local(items: list[dict]) -> list[dict]:
            out = []
            for item in items:
                local = dict(item)
                local["frame"] = item["frame"] - first_abs
                if 0 <= local["frame"] < len(self.detections):
                    out.append(local)
            return out

        return {
            "detections": self.detections,
            "tracks": _local(self.tracks),
            "poses": _local(self.poses),
            "flow": _local(self.flow),
            "metadata": {
                "video_id": "live",
                "fps": fps,
                "frame_width": width,
                "frame_height": height,
                "timestamp": 0,
                "camera_id": 0,
            },
        }

    def _score_latest(self, width: float, height: float, fps: float) -> Optional[float]:
        if len(self.detections) < self.window_frames:
            return None
        if self.frame_idx - self.last_score_frame < self.stride_frames:
            return None

        data = self._remap_buffer(width, height, fps)
        windows = self.extractor.extract_windows(data)
        if not windows:
            return None
        seq = np.asarray(windows[-1]["sequence"], dtype=np.float32)[None, ...]
        seq, _, _ = normalize_features(seq, self.mean, self.std)
        with torch.no_grad():
            score = float(
                self.model.compute_anomaly_score(
                    torch.as_tensor(seq, dtype=torch.float32).to(self.device)
                )
                .cpu()
                .numpy()[0]
            )
        self.last_score_frame = self.frame_idx
        self.score_hist.append(score)
        self.score = float(np.mean(self.score_hist))
        self.anomaly_active = self.score >= self.threshold
        return self.score

    def run(self) -> bool:
        """Open a live window; press 'q' or stop_event to quit. Returns last anomaly flag."""
        if isinstance(self.source, int):
            cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(self.source)
        else:
            cap = cv2.VideoCapture(str(self.source))
        if not cap.isOpened():
            raise RuntimeError(f"Could not open video source: {self.source}")

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        fps = cap.get(cv2.CAP_PROP_FPS) or self.extractor.fps
        width = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640
        height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480
        diag = float(np.hypot(width, height)) or 1.0
        use_flow = self.extractor.extract_flow
        flow_w = int(self.extractor.flow_downscale_width)
        flow_h = max(1, int(round(height * flow_w / max(1.0, width))))
        flow_diag = float(np.hypot(flow_w, flow_h)) or 1.0

        print(f"[BiLSTM] Live on source={self.source}. Press 'q' to quit.")
        win = "KAGE BiLSTM Anomaly"
        try:
            while True:
                if self.stop_event is not None and self.stop_event.is_set():
                    break
                ret, frame = cap.read()
                if not ret:
                    break

                frame_det, person_boxes, frame_tracks, frame_poses, self.prev_center = (
                    _pose_frame(
                        self.yolo, frame, self.frame_idx, self.prev_center, diag
                    )
                )
                self.detections.append(frame_det)
                self.tracks.extend(frame_tracks)
                self.poses.extend(frame_poses)

                if use_flow:
                    gray = cv2.cvtColor(
                        cv2.resize(frame, (flow_w, flow_h)), cv2.COLOR_BGR2GRAY
                    )
                    entry = _flow_entry(
                        self.prev_gray,
                        gray,
                        person_boxes,
                        flow_w,
                        flow_h,
                        width,
                        height,
                        flow_diag,
                        self.frame_idx,
                    )
                    if entry:
                        self.flow.append(entry)
                    self.prev_gray = gray

                try:
                    self._score_latest(width, height, fps)
                except Exception as exc:
                    # Don't kill the window on a single bad window.
                    if self.frame_idx % 60 == 0:
                        print(f"[BiLSTM] score skip: {exc}")

                display = frame.copy()
                for box in frame_det["boxes"]:
                    x1, y1, x2, y2 = map(int, box["bbox"])
                    color = (0, 0, 255) if self.anomaly_active else (0, 200, 0)
                    cv2.rectangle(display, (x1, y1), (x2, y2), color, 2)

                status = "ANOMALY" if self.anomaly_active else "NORMAL"
                fill = (0, 0, 220) if self.anomaly_active else (40, 180, 40)
                cv2.rectangle(display, (8, 8), (420, 78), (0, 0, 0), -1)
                cv2.putText(
                    display,
                    f"BiLSTM  {status}  score={self.score:.3f}",
                    (16, 38),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    fill,
                    2,
                )
                need = max(0, self.window_frames - len(self.detections))
                cv2.putText(
                    display,
                    f"thr={self.threshold:.3f}  buffer={len(self.detections)}"
                    + (f"  warming({need})" if need else ""),
                    (16, 68),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (220, 220, 220),
                    1,
                )
                cv2.imshow(win, display)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                self.frame_idx += 1
        finally:
            cap.release()
            try:
                cv2.destroyWindow(win)
            except Exception:
                cv2.destroyAllWindows()
            print("[BiLSTM] Stopped.")
        return bool(self.anomaly_active)

    def run_headless(self) -> bool:
        """Score a video file without UI (for batch eval)."""
        if isinstance(self.source, int):
            raise ValueError("run_headless requires a video file path")
        detect_cfg = self.config
        # Reuse offline path via detect-like scoring
        extractor = self.extractor
        video_data = _extract_video_data(self.source, extractor)
        windows = extractor.extract_windows(video_data)
        if not windows:
            return False
        seqs = np.stack([w["sequence"] for w in windows]).astype(np.float32)
        seqs, _, _ = normalize_features(seqs, self.mean, self.std)
        with torch.no_grad():
            scores = (
                self.model.compute_anomaly_score(
                    torch.as_tensor(seqs, dtype=torch.float32).to(self.device)
                )
                .cpu()
                .numpy()
            )
        mean_score = float(scores.mean())
        return mean_score >= self.threshold


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", type=str, default="config/temporal_config.yaml"
    )
    parser.add_argument("--video", type=str, required=True)
    parser.add_argument("--live", action="store_true", help="Open live OpenCV window")
    parser.add_argument("--threshold_scale", type=float, default=1.0)
    args = parser.parse_args()
    if args.live:
        cfg = Path(args.config)
        if not cfg.is_absolute():
            cfg = Path(__file__).resolve().parents[2] / cfg
        ckpt = Path(__file__).resolve().parents[2] / "experiments" / "checkpoints_temporal" / "best_model.pth"
        AnomalyDetector(
            str(cfg), str(ckpt), source=args.video, threshold_scale=args.threshold_scale
        ).run()
    else:
        detect(args.config, args.video)
