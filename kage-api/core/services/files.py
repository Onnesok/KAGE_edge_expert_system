"""Safe file access — wraps the existing files service."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def resolve_safe_path(path: str) -> Path:
    from services.files_service import resolve_safe_path as _resolve

    return _resolve(path)


def list_folder(folder: str = "camera") -> list[dict[str, Any]]:
    from services.files_service import list_folder as _list

    return _list(folder)


def extract_attachments(text: str) -> list[dict[str, Any]]:
    try:
        from services.files_service import extract_attachments as _extract

        return _extract(text)
    except Exception:
        return []


def file_url(path: str) -> str:
    from services.files_service import file_url as _url

    return _url(path)
