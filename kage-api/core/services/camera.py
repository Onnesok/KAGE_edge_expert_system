"""Thread-safe, web-first camera manager.

Exactly one capture thread owns the device. Frames land in a buffer guarded by a
lock; the MJPEG generator and `take_photo`/`analyze_frame` read from the buffer
(never re-opening the device). Lifecycle is independent of any chat turn and is
driven by explicit start/stop, so "stop the camera" is always safe and immediate.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[3]
CAMERA_DIR = ROOT / "camera"

try:
    import cv2

    _CV2 = True
except Exception:  # pragma: no cover
    _CV2 = False


class CameraManager:
    def __init__(self, device_index: int = 0) -> None:
        self.device_index = device_index
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._latest_jpeg: Optional[bytes] = None
        self._latest_at: float = 0.0
        self._running = False
        self._error: str = ""

    # ------------------------------------------------------------------ #
    def is_running(self) -> bool:
        return self._running

    def status(self) -> dict:
        return {
            "running": self._running,
            "has_frame": self._latest_jpeg is not None,
            "last_frame_age": (time.time() - self._latest_at) if self._latest_at else None,
            "error": self._error,
        }

    # ------------------------------------------------------------------ #
    def start(self) -> dict:
        if not _CV2:
            return {"ok": False, "error": "opencv-python not installed"}
        with self._lock:
            if self._running:
                return {"ok": True, "already": True}
            self._stop.clear()
            self._error = ""
            self._thread = threading.Thread(target=self._capture_loop, daemon=True)
            self._thread.start()
            self._running = True
        # Give the device a moment to produce the first frame.
        for _ in range(20):
            if self._latest_jpeg is not None or self._error:
                break
            time.sleep(0.1)
        if self._error:
            return {"ok": False, "error": self._error}
        return {"ok": True, "running": True}

    def stop(self) -> dict:
        with self._lock:
            if not self._running:
                return {"ok": True, "already_stopped": True}
            self._stop.set()
            thread = self._thread
        if thread:
            thread.join(timeout=3)
        with self._lock:
            self._running = False
            self._thread = None
        return {"ok": True, "stopped": True}

    def _capture_loop(self) -> None:
        cap = None
        try:
            try:
                cap = cv2.VideoCapture(self.device_index, cv2.CAP_DSHOW)
            except Exception:
                cap = cv2.VideoCapture(self.device_index)
            if not cap or not cap.isOpened():
                self._error = "Cannot access camera device"
                return
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.05)
                    continue
                ok2, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                if ok2:
                    self._latest_jpeg = buf.tobytes()
                    self._latest_at = time.time()
                time.sleep(0.03)  # ~30 fps cap
        except Exception as exc:  # pragma: no cover
            self._error = f"Camera loop error: {exc}"
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass

    # ------------------------------------------------------------------ #
    def latest_jpeg(self) -> Optional[bytes]:
        return self._latest_jpeg

    def mjpeg_generator(self):
        """Yield multipart MJPEG frames until the camera stops."""
        boundary = b"--frame\r\n"
        placeholder_sent = False
        while True:
            frame = self._latest_jpeg
            if frame is None:
                if not self._running and placeholder_sent:
                    break
                time.sleep(0.1)
                placeholder_sent = True
                continue
            placeholder_sent = True
            yield boundary + b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            if not self._running:
                break
            time.sleep(0.05)

    def take_photo(self, filename: str = "photo.jpg") -> dict:
        """Capture a still. Uses the running stream buffer if active, else opens once."""
        CAMERA_DIR.mkdir(exist_ok=True)
        path = CAMERA_DIR / filename

        if self._running and self._latest_jpeg is not None:
            path.write_bytes(self._latest_jpeg)
            return {"ok": True, "path": f"camera/{filename}"}

        if not _CV2:
            return {"ok": False, "error": "opencv-python not installed"}

        cap = None
        try:
            try:
                cap = cv2.VideoCapture(self.device_index, cv2.CAP_DSHOW)
            except Exception:
                cap = cv2.VideoCapture(self.device_index)
            if not cap or not cap.isOpened():
                return {"ok": False, "error": "Cannot access camera"}
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            ok, frame = cap.read()
            if not ok:
                return {"ok": False, "error": "Failed to capture frame"}
            cv2.imwrite(str(path), frame)
            return {"ok": True, "path": f"camera/{filename}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass


# Singleton
camera = CameraManager()
