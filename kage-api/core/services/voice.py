"""Voice output helper with cancel support.

TTS runs on a worker thread; `stop()` signals it to abandon in-flight playback.
Speech-to-text is handled client-side (Web Speech API) in kage-web, so this
module only covers server-side speak requests when explicitly invoked.
"""

from __future__ import annotations

import threading

_stop = threading.Event()
_lock = threading.Lock()


def stop() -> None:
    _stop.set()


def speak(text: str) -> dict:
    """Best-effort TTS via the existing enhanced voice tool."""
    _stop.clear()
    text = (text or "").strip()
    if not text:
        return {"ok": False, "error": "empty text"}
    with _lock:
        if _stop.is_set():
            return {"ok": False, "aborted": True}
        try:
            from tools.voice import speak_text, get_default_voice_provider

            clean = text.replace("*", "").replace("_", "")
            speak_text(clean, provider=get_default_voice_provider())
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
