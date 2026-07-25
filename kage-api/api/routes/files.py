"""Safe project file access (images, text, listings)."""

from __future__ import annotations

import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from core.services.files import list_folder, resolve_safe_path

router = APIRouter()


@router.get("/api/files/list")
def files_list(folder: str = "camera"):
    try:
        return {"folder": folder, "files": list_folder(folder)}
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/api/files/content")
def files_content(path: str):
    try:
        target = resolve_safe_path(path)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    media_type, _ = mimetypes.guess_type(str(target))
    return FileResponse(
        target, media_type=media_type or "application/octet-stream", filename=target.name
    )


@router.get("/api/files/text")
def files_text(path: str):
    try:
        target = resolve_safe_path(path)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return JSONResponse({"path": path, "content": content, "name": target.name})
