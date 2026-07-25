"""Install / list / remove Skills uploaded from the web, and sync the registry."""

from __future__ import annotations

import io
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any

from core.skills.loader import STORE_DIR, LoadedSkill, load_all, load_skill
from core.tools.registry import registry

_SAFE_NAME = re.compile(r"[^a-zA-Z0-9_\-]+")

# Cache of loaded skills for prompt composition.
_loaded: list[LoadedSkill] = []


def _safe_name(name: str) -> str:
    cleaned = _SAFE_NAME.sub("_", (name or "").strip()).strip("_")
    return cleaned or "skill"


def refresh() -> list[LoadedSkill]:
    """Reload all installed skills and push their tools into the registry."""
    global _loaded
    _loaded = load_all()
    specs = []
    for skill in _loaded:
        specs.extend(skill.tools)
    registry.set_skill_tools(specs)
    return _loaded


def loaded_skills() -> list[LoadedSkill]:
    return list(_loaded)


def instructions_fragments(enabled: list[str] | None = None) -> list[tuple[str, str]]:
    """Return [(skill_name, instructions_md)] for active skills."""
    out: list[tuple[str, str]] = []
    for skill in _loaded:
        if enabled is not None and skill.name not in enabled:
            continue
        if skill.instructions.strip():
            out.append((skill.name, skill.instructions.strip()))
    return out


def list_skills() -> list[dict[str, Any]]:
    return [
        {
            "name": s.name,
            "description": s.description,
            "tools": [t.name.split("__")[-1] for t in s.tools],
            "tool_count": len(s.tools),
            "has_instructions": bool(s.instructions.strip()),
        }
        for s in _loaded
    ]


def install_from_bytes(filename: str, data: bytes) -> dict[str, Any]:
    """Install a skill from an uploaded .zip (folder) or a single SKILL.md."""
    filename = filename or "skill"
    try:
        if filename.lower().endswith(".zip") or _looks_like_zip(data):
            return _install_zip(data)
        if filename.lower().endswith(".md"):
            return _install_single_md(data)
        # Fallback: try zip, then md
        if _looks_like_zip(data):
            return _install_zip(data)
        return _install_single_md(data)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _looks_like_zip(data: bytes) -> bool:
    return data[:2] == b"PK"


def _install_zip(data: bytes) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        manifest_names = [n for n in names if n.rsplit("/", 1)[-1] == "SKILL.md"]
        if not manifest_names:
            return {"ok": False, "error": "No SKILL.md found in archive"}
        # Use the shallowest SKILL.md as the skill root.
        manifest_names.sort(key=lambda n: n.count("/"))
        root_prefix = manifest_names[0].rsplit("SKILL.md", 1)[0]

        # Determine skill name from manifest.
        manifest_bytes = zf.read(manifest_names[0])
        skill_name = _name_from_manifest(manifest_bytes)
        dest = STORE_DIR / _safe_name(skill_name)
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True, exist_ok=True)

        for member in names:
            if member.endswith("/"):
                continue
            if not member.startswith(root_prefix):
                continue
            rel = member[len(root_prefix):]
            if not rel or ".." in rel.split("/"):
                continue
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(member))

    loaded = load_skill(dest)
    if not loaded:
        shutil.rmtree(dest, ignore_errors=True)
        return {"ok": False, "error": "Invalid skill (SKILL.md failed to load)"}
    refresh()
    return {"ok": True, "name": loaded.name, "tools": [t.name for t in loaded.tools]}


def _install_single_md(data: bytes) -> dict[str, Any]:
    name = _name_from_manifest(data)
    dest = STORE_DIR / _safe_name(name)
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "SKILL.md").write_bytes(data)
    loaded = load_skill(dest)
    if not loaded:
        shutil.rmtree(dest, ignore_errors=True)
        return {"ok": False, "error": "Invalid SKILL.md"}
    refresh()
    return {"ok": True, "name": loaded.name, "tools": [t.name for t in loaded.tools]}


def _name_from_manifest(data: bytes) -> str:
    text = data.decode("utf-8", errors="replace")
    m = re.search(r"^\s*name\s*:\s*(.+)$", text, re.MULTILINE)
    if m:
        return m.group(1).strip().strip("\"'")
    return "skill"


def remove(name: str) -> dict[str, Any]:
    dest = STORE_DIR / _safe_name(name)
    if not dest.exists():
        return {"ok": False, "error": "Skill not found"}
    shutil.rmtree(dest, ignore_errors=True)
    refresh()
    return {"ok": True, "removed": name}
