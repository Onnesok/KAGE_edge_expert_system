"""Health + system status."""

from __future__ import annotations

import os
import socket
import time

from fastapi import APIRouter

router = APIRouter()


@router.get("/api/health")
@router.get("/health")
def health():
    return {"status": "running", "timestamp": time.time()}


def _lan_ip() -> str | None:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


@router.get("/api/status")
@router.get("/status")
def status():
    from core.llm import registry as llm_registry
    from core.services.camera import camera
    from core.services.sensors import get_elsa_status
    from core.session import manager as session_manager

    elsa = get_elsa_status()
    providers = llm_registry.provider_status()
    subscribers = sum(len(s.subscribers) for s in session_manager.all_sessions())

    lan = _lan_ip()
    web_port = int(os.getenv("KAGE_WEB_PORT", "3000"))
    return {
        "status": "running",
        "websocket_clients": subscribers,
        "camera_active": camera.is_running(),
        "elsa_connected": elsa["connected"],
        "elsa_source": elsa["source"],
        "ollama_available": providers.get("ollama", {}).get("available", False),
        "providers": providers,
        "active_provider": (
            __import__("core.config", fromlist=["active"]).active().get("provider")
        ),
        "web_ui": f"http://{lan}:{web_port}/app" if lan else "http://localhost:3000/app",
        "lan_ip": lan,
        "web_port": web_port,
        "api_port": int(os.getenv("KAGE_API_PORT", "8000")),
        "ws_port": int(os.getenv("KAGE_API_PORT", "8000")),
        "timestamp": time.time(),
    }
