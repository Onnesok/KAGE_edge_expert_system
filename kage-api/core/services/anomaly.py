"""BiLSTM (temporal) elderly anomaly detection for kage-api.

Wraps tools.anomaly_detection so the agent / Camera tab can start/stop a live
OpenCV window using the thesis temporal BiLSTM checkpoint.
"""

from __future__ import annotations

import threading
from typing import Any

_lock = threading.Lock()
_thread: threading.Thread | None = None
_running = False
_start_error: str | None = None


def status() -> dict[str, Any]:
    return {"running": _running, "error": _start_error}


def start(source: int | str = 0, threshold_scale: float = 1.0) -> dict[str, Any]:
    """Start BiLSTM anomaly detection in a background thread."""
    global _thread, _running, _start_error
    with _lock:
        if _running:
            return {"ok": True, "message": "Anomaly detection is already running."}

        # Validate checkpoint on the caller thread so the UI gets a real error.
        try:
            from tools.anomaly_detection import prepare_anomaly_model

            model_path, copied = prepare_anomaly_model()
        except Exception as exc:
            _start_error = str(exc)
            return {
                "ok": False,
                "message": (
                    f"Cannot start BiLSTM anomaly detection: {exc}\n"
                    "Copy best_model.pth → "
                    "training/experiments/checkpoints_temporal/best_model.pth"
                ),
            }

        ready = threading.Event()
        boot_err: list[str] = []

        def _run() -> None:
            global _running, _start_error
            _running = True
            _start_error = None
            ready.set()
            try:
                from tools.anomaly_detection import start_anomaly_detection

                start_anomaly_detection(
                    source=source, threshold_scale=threshold_scale
                )
            except Exception as exc:
                _start_error = str(exc)
                boot_err.append(str(exc))
                print(f"[Anomaly] thread error: {exc}")
            finally:
                _running = False

        _thread = threading.Thread(
            target=_run, name="KageBiLSTMAnomaly", daemon=True
        )
        _thread.start()
        ready.wait(timeout=2.0)

        note = f" (from {copied})" if copied else ""
        return {
            "ok": True,
            "message": (
                f"BiLSTM anomaly detection started (source={source}, "
                f"threshold_scale={threshold_scale}, model={model_path.name}"
                f"{note}). OpenCV window on the host PC — press 'q' to quit. "
                "Needs ~10s of person footage before the first score."
            ),
        }


def stop() -> dict[str, Any]:
    try:
        from tools.anomaly_detection import stop_anomaly_detection

        msg = stop_anomaly_detection()
        return {"ok": True, "message": msg}
    except Exception as exc:
        return {"ok": False, "message": f"Failed to stop anomaly detection: {exc}"}


def batch(threshold_scale: float = 1.0) -> dict[str, Any]:
    """Run batch evaluation over training videos (blocking)."""
    try:
        from tools.batch_anomaly_detection import batch_detect_videos

        result = batch_detect_videos(threshold_scale=threshold_scale)
        return {"ok": True, "message": str(result)}
    except Exception as exc:
        return {"ok": False, "message": f"Batch anomaly detection failed: {exc}"}
