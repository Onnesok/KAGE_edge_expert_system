"""Runtime settings adjustable from the web console."""

from __future__ import annotations

import os
from typing import Any

_elsa_ip: str = os.getenv("MOCHI_SERVER_IP", os.getenv("ELSA_SERVER_IP", "192.168.4.1"))


def get_elsa_ip() -> str:
    return _elsa_ip


def set_elsa_ip(ip: str) -> str:
    global _elsa_ip
    cleaned = (ip or "").strip()
    if not cleaned:
        raise ValueError("ELSA IP cannot be empty")
    _elsa_ip = cleaned
    try:
        from utils.mochi_client import get_mochi_client

        client = get_mochi_client()
        client.server_ip = cleaned
        client.base_url = f"http://{cleaned}"
        client.sensor_endpoint = f"{client.base_url}/api/sensors/json"
        client.status_endpoint = f"{client.base_url}/api/status"
    except Exception:
        pass
    return _elsa_ip


def get_settings() -> dict[str, Any]:
    return {
        "elsa_ip": get_elsa_ip(),
        "mock_sensors": os.getenv("KAGE_MOCK_SENSORS", "").lower() in ("1", "true", "yes"),
    }
