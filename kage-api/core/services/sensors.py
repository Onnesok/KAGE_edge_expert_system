"""Sensor access — wraps the existing (working) sensor service with mock fallback."""

from __future__ import annotations

from typing import Any


def get_sensors(use_mock: bool = False) -> dict[str, Any]:
    from services.sensor_service import get_sensors as _get

    data = _get(use_mock=use_mock)
    # Trust the service: live payloads set connected=True; offline/mock are False.
    connected = bool(data.get("connected")) and not data.get("mock")
    return {**data, "connected": connected}


def get_elsa_status(force_refresh: bool = False) -> dict[str, Any]:
    from services.sensor_service import get_elsa_status as _status

    return _status(force_refresh=force_refresh)


def sensor_snapshot_text() -> str:
    """A compact snapshot of REAL sensor data for prompt context.

    Returns "" unless the ELSA/Mochi hardware is actually connected. We never
    inject mock/demo numbers into the model's context, or it would present
    fabricated readings as real (e.g. answering "hello" with fake air quality).
    """
    try:
        data = get_sensors()
    except Exception:
        return ""
    if not data or not data.get("connected") or data.get("mock"):
        return ""
    bits = []
    for key, label, unit in (
        ("temperature", "temp", "C"),
        ("humidity", "humidity", "%"),
        ("pm25", "PM2.5", "ug/m3"),
        ("co2", "CO2", "ppm"),
    ):
        val = data.get(key)
        if val is not None:
            bits.append(f"{label} {val}{unit}")
    if not bits:
        return ""
    return "Live environment sensors (ELSA): " + ", ".join(bits)
