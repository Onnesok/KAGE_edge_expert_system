"""BiLSTM temporal anomaly detection — framework entry point.

Uses training/src/inference/realtime_detect.AnomalyDetector with the temporal
(BiLSTM) checkpoint under training/experiments/checkpoints_temporal/.
"""

from __future__ import annotations

import shutil
import sys
import threading
from pathlib import Path
from typing import Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
TRAINING_DIR = ROOT / "training"
DEFAULT_CONFIG = TRAINING_DIR / "config" / "temporal_config.yaml"
TEMPORAL_CKPT = (
    TRAINING_DIR / "experiments" / "checkpoints_temporal" / "best_model.pth"
)
TARGET_MODEL = ROOT / "models" / "anomaly_detector_bilstm.pth"

_stop_event = threading.Event()
_running = False
_last_error: Optional[str] = None


def _is_lstm_checkpoint(path: Path) -> bool:
    try:
        import torch

        ck = torch.load(path, map_location="cpu", weights_only=False)
        model_type = ((ck.get("config") or {}).get("model") or {}).get("type")
        if model_type == "lstm":
            return True
        # Some older dumps omit type but have LSTM weights.
        keys = ck.get("model_state_dict") or {}
        return any("lstm" in k for k in keys)
    except Exception:
        return False


def prepare_anomaly_model() -> Tuple[Path, Optional[Path]]:
    """
    Resolve a BiLSTM checkpoint.

    Preference order:
      1. models/anomaly_detector_bilstm.pth (if type=lstm)
      2. training/experiments/checkpoints_temporal/best_model.pth
      3. any other *temporal* best_model.pth under training/
    """
    TARGET_MODEL.parent.mkdir(parents=True, exist_ok=True)

    if TARGET_MODEL.exists() and _is_lstm_checkpoint(TARGET_MODEL):
        return TARGET_MODEL, None

    candidates = [
        TEMPORAL_CKPT,
        TRAINING_DIR / "models" / "checkpoints_temporal" / "best_model.pth",
        TRAINING_DIR / "experiments" / "checkpoints_temporal" / "best_model.pth",
    ]
    # Broader search for a BiLSTM weight file
    for p in TRAINING_DIR.rglob("best_model.pth"):
        if p not in candidates:
            candidates.append(p)

    source = None
    for cand in candidates:
        if cand.exists() and _is_lstm_checkpoint(cand):
            source = cand
            break

    if source is None:
        raise FileNotFoundError(
            "No BiLSTM checkpoint found.\n"
            "Copy your trained temporal weights to:\n"
            f"  {TEMPORAL_CKPT}\n"
            "(Only that file — not the whole old training folder.)\n"
            "Expected model type: lstm (see temporal_config.yaml)."
        )

    shutil.copy2(source, TARGET_MODEL)
    return TARGET_MODEL, source


def start_anomaly_detection(
    source: int | str = 0,
    threshold_scale: float = 1.0,
    config_path: Path = DEFAULT_CONFIG,
):
    """Start live BiLSTM anomaly detection (OpenCV window on the host)."""
    global _running, _last_error
    if _running:
        print("[Anomaly] Detection already running.")
        return

    _stop_event.clear()
    _running = True
    _last_error = None
    try:
        model_path, copied_from = prepare_anomaly_model()
        if copied_from:
            print(f"[Anomaly] Copied BiLSTM checkpoint from: {copied_from}")
        print(f"[Anomaly] Using BiLSTM model: {model_path}")

        training_root = TRAINING_DIR
        training_src = TRAINING_DIR / "src"
        for p in (str(training_root), str(training_src)):
            if p not in sys.path:
                sys.path.insert(0, p)

        from inference.realtime_detect import AnomalyDetector

        cfg = Path(config_path)
        if not cfg.exists():
            cfg = DEFAULT_CONFIG

        detector = AnomalyDetector(
            str(cfg),
            str(model_path),
            source=source,
            threshold_scale=threshold_scale,
            stop_event=_stop_event,
        )
        detector.run()
    except Exception as exc:
        _last_error = str(exc)
        print(f"[Anomaly] ERROR: {exc}")
        raise
    finally:
        _running = False


def stop_anomaly_detection() -> str:
    """Signal the running anomaly detector to stop."""
    if not _running:
        return "Anomaly detection is not running."
    _stop_event.set()
    return "Stopping BiLSTM anomaly detection…"


def last_error() -> Optional[str]:
    return _last_error
