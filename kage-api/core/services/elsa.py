"""ELSA / Mochi hardware settings passthrough."""

from __future__ import annotations


def get_elsa_ip() -> str:
    from services.settings_service import get_elsa_ip as _get

    return _get()


def set_elsa_ip(ip: str) -> str:
    from services.settings_service import set_elsa_ip as _set

    return _set(ip)
