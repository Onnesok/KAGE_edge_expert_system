"""Safe project file access for web-first UI (images, text, downloads)."""

from __future__ import annotations

import mimetypes
import re
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ALLOWED_TOP_DIRS = frozenset({
    "camera",
    "output",
    "files",
    "results",
    "research paper",
    "logs",
})

_IMAGE_EXT = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"})
_TEXT_EXT = frozenset({".txt", ".md", ".json", ".csv", ".log", ".html", ".xml"})

_PATH_IN_TEXT = re.compile(
    r"(?:"
    r"camera/[\w.\-]+\.(?:jpg|jpeg|png|webp|gif|bmp)"
    r"|(?:saved to|written to|created at|file at|path:?)\s+"
    r"([\w./\\\-]+\.(?:jpg|jpeg|png|webp|gif|txt|md|json|csv|log|html|pdf))"
    r")",
    re.IGNORECASE,
)


def resolve_safe_path(relative_path: str) -> Path:
    """Resolve a repo-relative path; raise ValueError if outside allowed dirs."""
    cleaned = relative_path.strip().replace("\\", "/").lstrip("/")
    if not cleaned or ".." in cleaned.split("/"):
        raise ValueError("Invalid path")

    top = cleaned.split("/")[0]
    if top not in ALLOWED_TOP_DIRS:
        raise ValueError(f"Access denied for '{top}'")

    candidate = (ROOT / cleaned).resolve()
    try:
        candidate.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("Path escapes project root") from exc

    return candidate


def file_url(path: str) -> str:
    from urllib.parse import quote

    return f"/api/files/content?path={quote(path.replace(chr(92), '/'))}"


def _attachment_for_path(rel_path: str) -> Optional[dict[str, Any]]:
    rel = rel_path.replace("\\", "/").lstrip("/")
    try:
        full = resolve_safe_path(rel)
    except ValueError:
        return None
    if not full.exists() or not full.is_file():
        return None

    ext = full.suffix.lower()
    kind = "file"
    if ext in _IMAGE_EXT:
        kind = "image"
    elif ext in _TEXT_EXT:
        kind = "text"

    return {
        "type": kind,
        "path": rel,
        "name": full.name,
        "size": full.stat().st_size,
        "url": file_url(rel),
    }


def extract_attachments(text: str) -> list[dict[str, Any]]:
    """Find openable files referenced in tool/chat output."""
    if not text:
        return []

    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    for match in _PATH_IN_TEXT.finditer(text):
        raw = match.group(1) if match.lastindex else match.group(0)
        if not raw:
            continue
        raw = raw.strip().replace("\\", "/")
        if raw.lower().startswith("camera/") or raw.split("/")[0] in ALLOWED_TOP_DIRS:
            rel = raw
        elif "/" not in raw and raw.lower().endswith(tuple(_IMAGE_EXT)):
            rel = f"camera/{raw}"
        else:
            continue

        if rel in seen:
            continue
        seen.add(rel)
        att = _attachment_for_path(rel)
        if att:
            found.append(att)

    for match in re.finditer(r"\bcamera/[\w.\-]+\.(?:jpg|jpeg|png|webp|gif|bmp)\b", text, re.I):
        rel = match.group(0).replace("\\", "/")
        if rel in seen:
            continue
        seen.add(rel)
        att = _attachment_for_path(rel)
        if att:
            found.append(att)

    return found


def list_folder(folder: str = "camera") -> list[dict[str, Any]]:
    folder = folder.strip().replace("\\", "/").strip("/")
    if folder.split("/")[0] not in ALLOWED_TOP_DIRS:
        raise ValueError("Folder not allowed")

    base = resolve_safe_path(folder)
    if not base.exists():
        return []

    items: list[dict[str, Any]] = []
    for entry in sorted(base.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not entry.is_file():
            continue
        rel = str(entry.relative_to(ROOT)).replace("\\", "/")
        att = _attachment_for_path(rel)
        if att:
            att["modified"] = entry.stat().st_mtime
            items.append(att)
    return items
