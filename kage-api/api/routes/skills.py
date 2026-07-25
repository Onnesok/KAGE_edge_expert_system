"""Skills — list / upload / delete."""

from __future__ import annotations

from fastapi import APIRouter, File, UploadFile

from core.skills import manager as skills_manager

router = APIRouter()


@router.get("/api/skills")
def list_skills():
    return {"skills": skills_manager.list_skills()}


@router.post("/api/skills")
async def upload_skill(file: UploadFile = File(...)):
    data = await file.read()
    return skills_manager.install_from_bytes(file.filename or "skill", data)


@router.delete("/api/skills/{name}")
def delete_skill(name: str):
    return skills_manager.remove(name)


@router.post("/api/skills/refresh")
def refresh_skills():
    skills_manager.refresh()
    return {"ok": True, "skills": skills_manager.list_skills()}
