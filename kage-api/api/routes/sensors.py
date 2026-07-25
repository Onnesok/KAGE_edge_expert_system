"""Environmental sensors + ELSA Wi‑Fi helpers."""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter

from core.services.sensors import get_elsa_status, get_sensors

router = APIRouter()


def _wifi_manager():
    from utils.wifi_manager import get_wifi_manager

    return get_wifi_manager()


@router.get("/api/sensors/latest")
@router.get("/sensors/latest")
def sensors_latest(mock: bool = False):
    # mock=true only when explicitly requested (demos); Sensors tab never passes it.
    return get_sensors(use_mock=mock)


@router.post("/api/sensors/retry")
@router.post("/sensors/retry")
def sensors_retry():
    """Force re-probe ELSA and return the latest (non-mock) reading."""
    get_elsa_status(force_refresh=True)
    # Small wait so the background probe can finish for a sync reply.
    import time

    time.sleep(0.8)
    get_elsa_status(force_refresh=True)
    data = get_sensors(use_mock=False)
    return {"ok": bool(data.get("connected")), "sensors": data}


@router.post("/api/sensors/snapshot")
@router.post("/sensors/snapshot")
def sensors_snapshot() -> dict[str, Any]:
    """Briefly hop to the ELSA AP, grab one live reading, then return to the
    internet Wi‑Fi. Lets a single-radio PC keep internet while still sampling
    the sensor on demand.
    """
    import time

    from services.sensor_service import probe_elsa

    mgr = _wifi_manager()
    try:
        started_on = mgr.get_current_wifi_network()
    except Exception:
        started_on = None

    on_elsa_already = bool(started_on and started_on == mgr.mochi_ssid)
    switched = False

    try:
        if not on_elsa_already:
            from utils.wifi_manager import reconnect_to_mochi

            if started_on and started_on != mgr.mochi_ssid:
                mgr.previous_network = started_on
            reconnect_to_mochi()
            switched = True
            time.sleep(2.0)

        connected, _source, live = probe_elsa()
        data = live if (connected and live) else get_sensors(use_mock=False)
    finally:
        if switched:
            try:
                from utils.wifi_manager import switch_to_internet_wifi

                preferred = started_on or os.getenv("REGULAR_WIFI_SSID") or None
                switch_to_internet_wifi(
                    preferred_ssid=preferred, wait_for_internet=False
                )
            except Exception:
                pass

    try:
        returned_to = mgr.get_current_wifi_network()
    except Exception:
        returned_to = None

    ok = bool(data.get("connected"))
    return {
        "ok": ok,
        "sensors": data,
        "started_on": started_on,
        "returned_to": returned_to,
        "message": (
            "Snapshot captured"
            if ok
            else "Could not read ELSA — check the sensor is powered on"
        ),
    }


@router.get("/api/sensors/wifi")
@router.get("/sensors/wifi")
def wifi_status() -> dict[str, Any]:
    try:
        mgr = _wifi_manager()
        current = mgr.get_current_wifi_network()
        elsa_ssid = mgr.mochi_ssid
        regular = (
            os.getenv("REGULAR_WIFI_SSID")
            or getattr(mgr, "previous_network", None)
            or ""
        )
        return {
            "ok": True,
            "supported": mgr.is_windows,
            "current_ssid": current,
            "elsa_ssid": elsa_ssid,
            "on_elsa": bool(current and current == elsa_ssid),
            "regular_ssid": regular or None,
            "elsa_ip": __import__(
                "services.settings_service", fromlist=["get_elsa_ip"]
            ).get_elsa_ip(),
        }
    except Exception as exc:
        return {"ok": False, "supported": False, "error": str(exc)}


@router.post("/api/sensors/wifi/elsa")
@router.post("/sensors/wifi/elsa")
def wifi_connect_elsa() -> dict[str, Any]:
    """Switch PC Wi‑Fi to the ELSA/Mochi AP (Grax_server by default)."""
    try:
        from utils.wifi_manager import reconnect_to_mochi

        mgr = _wifi_manager()
        before = mgr.get_current_wifi_network()
        if before and before != mgr.mochi_ssid:
            mgr.previous_network = before

        ok = reconnect_to_mochi()
        import time

        time.sleep(2.0)
        get_elsa_status(force_refresh=True)
        time.sleep(1.0)
        current = mgr.get_current_wifi_network()
        sensors = get_sensors(use_mock=False)
        return {
            "ok": ok,
            "message": (
                f"Connected to {current}"
                if ok and current
                else f"Tried to join {mgr.mochi_ssid} — check the AP is on"
            ),
            "current_ssid": current,
            "elsa_ssid": mgr.mochi_ssid,
            "on_elsa": bool(current and current == mgr.mochi_ssid),
            "sensors": sensors,
        }
    except Exception as exc:
        return {"ok": False, "message": str(exc)}


@router.post("/api/sensors/wifi/main")
@router.post("/sensors/wifi/main")
def wifi_connect_main() -> dict[str, Any]:
    """Switch PC Wi‑Fi back to the home/internet network."""
    try:
        from utils.wifi_manager import switch_to_internet_wifi

        preferred = os.getenv("REGULAR_WIFI_SSID") or None
        ok = switch_to_internet_wifi(preferred_ssid=preferred, wait_for_internet=True)
        mgr = _wifi_manager()
        current = mgr.get_current_wifi_network()
        return {
            "ok": ok,
            "message": (
                f"Connected to {current}"
                if current
                else "Switched toward main Wi‑Fi — verify connection"
            ),
            "current_ssid": current,
            "elsa_ssid": mgr.mochi_ssid,
            "on_elsa": bool(current and current == mgr.mochi_ssid),
        }
    except Exception as exc:
        return {"ok": False, "message": str(exc)}
