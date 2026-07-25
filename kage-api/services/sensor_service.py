"""Sensor helpers with mock fallback for demos."""

from __future__ import annotations

import json
import sys
import threading
import time
from typing import Any, Literal, Optional

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MOCK_SENSOR_PATH = (
    ROOT / "research paper" / "final" / "sensor_20260704_155230_stats_enriched.json"
)

ElsaSource = Literal["live", "mock"]

# The ELSA AP has no internet and a weak link, so give each probe the same
# generous window the (working) terminal client used, and retry a couple times.
_ELSA_PROBE_TIMEOUT = 5
_ELSA_PROBE_RETRIES = 3
# Short TTL so the console reflects a fresh connection within a few seconds.
_ELSA_CACHE_TTL = 5.0
# Keep showing the last good reading for a short window when a probe fails, so a
# single dropped packet on the unstable AP link doesn't flap the UI to "offline".
_ELSA_STICKY_WINDOW = 25.0
_elsa_lock = threading.Lock()
_elsa_cache: dict[str, Any] = {
    "connected": False,
    "source": "mock",
    "data": None,
    "at": 0.0,
    "last_success_at": 0.0,
    "refreshing": False,
}


# Last known-good value per field, carried forward when a fresh reading for that
# field is a sensor error (e.g. MH-Z19 CO2 = -1 warm-up or 5000 saturation), so
# the UI keeps showing the last real number instead of "—" or a bogus 5000.
_SENSOR_FIELDS = ("temperature", "humidity", "pm25", "pm10", "co2", "tvoc")
_last_good: dict[str, Any] = {}
_last_good_lock = threading.Lock()


def _is_valid_field(key: str, val: Any) -> bool:
    if not isinstance(val, (int, float)) or isinstance(val, bool):
        return False
    if key == "co2":
        # MH-Z19: -1 while warming up; 5000 is the range ceiling it pins to on
        # saturation / calibration drift. Neither is a trustworthy reading.
        return 0 < val < 5000
    if key == "temperature":
        return -40 <= val <= 125
    # PM / TVOC / humidity: negatives are sensor errors.
    return val >= 0


def _apply_carry_forward(reading: dict[str, Any]) -> dict[str, Any]:
    """Keep valid fields, and replace error values with the last good one."""
    with _last_good_lock:
        for key in _SENSOR_FIELDS:
            val = reading.get(key)
            if _is_valid_field(key, val):
                _last_good[key] = val
            elif key in _last_good:
                reading[key] = _last_good[key]
            else:
                reading[key] = None
    return reading


def _normalize_live_payload(data: dict[str, Any]) -> dict[str, Any]:
    normalized = _apply_carry_forward(dict(data))
    normalized["stale"] = False
    normalized["mock"] = False
    normalized["connected"] = True
    normalized["source"] = "live"
    normalized["timestamp"] = time.time()
    return normalized


def _try_fetch(client: Any) -> Optional[dict[str, Any]]:
    """Pull one sensor reading from a client, tolerating a flaky /api/status.

    On the unstable ELSA AP link the status endpoint sometimes times out even
    when the JSON endpoint answers, so we fall back to fetching the data
    directly instead of giving up on a failed availability check.
    """
    try:
        if client.check_server_availability():
            data = client.fetch_sensor_data()
            if data:
                return data
        elif getattr(client, "is_connected", False) and getattr(client, "current_data", None):
            return client.current_data
    except Exception:
        pass

    try:
        data = client.fetch_sensor_data()
        if data:
            return data
    except Exception:
        pass

    return None


def probe_elsa(timeout: float = _ELSA_PROBE_TIMEOUT) -> tuple[bool, ElsaSource, Optional[dict[str, Any]]]:
    """
    Check whether ELSA/Mochi hardware is reachable.

    Uses the same availability + JSON fetch sequence as check_elsa.py, but with
    retries so a single dropped packet on the weak AP link isn't fatal.
    """
    clients: list[Any] = []
    try:
        from services.settings_service import get_elsa_ip
        from utils.mochi_client import MochiClient

        client = MochiClient(server_ip=get_elsa_ip())
        client.timeout = timeout
        clients.append(client)
    except Exception:
        pass

    try:
        from utils.mochi_client import get_mochi_client

        client = get_mochi_client()
        client.timeout = timeout
        clients.append(client)
    except Exception:
        pass

    for attempt in range(max(1, _ELSA_PROBE_RETRIES)):
        for client in clients:
            data = _try_fetch(client)
            if data:
                return True, "live", _normalize_live_payload(data)
        if attempt < _ELSA_PROBE_RETRIES - 1:
            time.sleep(0.4)

    return False, "mock", None


def _refresh_elsa_cache() -> None:
    with _elsa_lock:
        if _elsa_cache["refreshing"]:
            return
        _elsa_cache["refreshing"] = True
        prev_data = _elsa_cache.get("data")
        prev_success = float(_elsa_cache.get("last_success_at") or 0)

    try:
        connected, _source, live_data = probe_elsa()
    except Exception:
        connected, live_data = False, None

    now = time.time()
    if connected and live_data:
        payload = {
            "connected": True,
            "source": "live",
            "data": live_data,
            "at": now,
            "last_success_at": now,
            "refreshing": False,
        }
    elif prev_data is not None and (now - prev_success) < _ELSA_STICKY_WINDOW:
        # Brief dropout on the unstable AP link — keep the last good reading
        # (flagged stale) instead of flapping the console to "offline".
        payload = {
            "connected": True,
            "source": "live",
            "data": {**prev_data, "stale": True},
            "at": now,
            "last_success_at": prev_success,
            "refreshing": False,
        }
    else:
        payload = {
            "connected": False,
            "source": "mock",
            "data": None,
            "at": now,
            "last_success_at": prev_success,
            "refreshing": False,
        }

    with _elsa_lock:
        _elsa_cache.update(payload)


def _schedule_elsa_refresh(force: bool = False) -> None:
    with _elsa_lock:
        age = time.time() - float(_elsa_cache.get("at") or 0)
        stale = age > _ELSA_CACHE_TTL or float(_elsa_cache.get("at") or 0) == 0
        if not force and not stale:
            return
        if _elsa_cache.get("refreshing"):
            return

    threading.Thread(target=_refresh_elsa_cache, daemon=True).start()


def fetch_live_sensors() -> Optional[dict[str, Any]]:
    status = get_elsa_status()
    return status.get("data") if status.get("connected") else None


def fetch_mock_sensors() -> dict[str, Any]:
    if MOCK_SENSOR_PATH.exists():
        with open(MOCK_SENSOR_PATH, encoding="utf-8") as f:
            stats = json.load(f)
        return {
            "temperature": stats.get("temperature", {}).get("mean", 28.4),
            "humidity": stats.get("humidity", {}).get("mean", 62.0),
            "pm25": stats.get("pm25", {}).get("mean", 18.0),
            "pm10": stats.get("pm10", {}).get("mean", 24.0),
            "co2": stats.get("co2", {}).get("mean", 812),
            "tvoc": stats.get("tvoc", {}).get("mean", 120),
            "airQuality": "Good",
            "stale": True,
            "mock": True,
            "connected": False,
            "source": "mock",
            "timestamp": time.time(),
        }

    return {
        "temperature": 28.4,
        "humidity": 62.0,
        "pm25": 18.0,
        "pm10": 24.0,
        "co2": 812,
        "tvoc": 120,
        "airQuality": "Good",
        "stale": True,
        "mock": True,
        "connected": False,
        "source": "mock",
        "timestamp": time.time(),
    }


def get_sensors(use_mock: bool = False) -> dict[str, Any]:
    """Return live ELSA readings, or an offline stub (no mock numbers by default)."""
    if use_mock:
        return fetch_mock_sensors()

    live = fetch_live_sensors()
    if live:
        return live

    # Explicit offline payload — UI must not show demo numbers.
    return {
        "temperature": None,
        "humidity": None,
        "pm25": None,
        "pm10": None,
        "co2": None,
        "tvoc": None,
        "airQuality": None,
        "stale": True,
        "mock": False,
        "connected": False,
        "source": "offline",
        "timestamp": time.time(),
    }


def get_elsa_status(force_refresh: bool = False) -> dict[str, Any]:
    """Return cached ELSA status; refresh runs in the background."""
    _schedule_elsa_refresh(force=force_refresh)
    with _elsa_lock:
        return {
            "connected": bool(_elsa_cache["connected"]),
            "source": _elsa_cache["source"],
            "data": _elsa_cache["data"],
        }


def _poller_loop() -> None:
    """Continuously refresh the ELSA cache in the background so UI reads are
    instant and stable regardless of the flaky AP link. Polls quickly while the
    sensor is reachable and backs off when it isn't."""
    while True:
        try:
            _refresh_elsa_cache()
        except Exception:
            pass
        with _elsa_lock:
            connected = bool(_elsa_cache.get("connected"))
        time.sleep(4.0 if connected else 12.0)


def start_poller() -> None:
    global _poller_started
    with _elsa_lock:
        if _poller_started:
            return
        _poller_started = True
    threading.Thread(target=_poller_loop, name="elsa-poller", daemon=True).start()


# Kick off the async background poller as soon as the module is imported.
_poller_started = False
start_poller()
