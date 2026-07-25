"""Parse SKILL.md manifests and turn declared tools into sandboxed ToolSpecs.

SKILL.md format (Claude/NanoClaw-style):

    ---
    name: weather
    description: Look up weather for a city.
    tools:
      - name: get_weather
        description: Get the current weather for a city.
        entry: "python get_weather.py"      # optional; run per call
        parameters:
          type: object
          properties:
            city: { type: string, description: City name }
          required: [city]
    ---
    # Instructions
    Free-form markdown appended to the system prompt when this skill is active.

A skill's `entry` command receives the tool-call arguments as JSON on stdin and
should print its result (text or JSON) to stdout. It runs with cwd jailed to the
skill directory, a timeout, and cooperative cancellation.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

try:
    import yaml

    _YAML = True
except Exception:  # pragma: no cover
    _YAML = False

from core.schemas import ToolSpec
from core.tools.base import ToolContext

STORE_DIR = Path(__file__).resolve().parent / "store"
STORE_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class LoadedSkill:
    name: str
    description: str
    instructions: str
    path: Path
    tools: list[ToolSpec] = field(default_factory=list)


def _split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    text = text.lstrip("\ufeff").strip()
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            fm_raw = text[3:end].strip()
            body = text[end + 4 :].strip()
            meta = yaml.safe_load(fm_raw) if _YAML else {}
            return (meta or {}), body
    return {}, text


def _make_subprocess_handler(skill_dir: Path, entry: str, tool_name: str):
    def handler(args: dict[str, Any], ctx: ToolContext) -> str:
        cmd = entry
        # `python foo.py` -> resolve interpreter for portability
        parts = cmd.split()
        if parts and parts[0] in ("python", "python3"):
            parts[0] = sys.executable
        try:
            proc = subprocess.Popen(
                parts,
                cwd=str(skill_dir),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        except Exception as exc:
            return f"Skill '{tool_name}' failed to start: {exc}"

        payload = json.dumps({"tool": tool_name, "arguments": args})
        try:
            proc.stdin.write(payload)  # type: ignore[union-attr]
            proc.stdin.close()  # type: ignore[union-attr]
        except Exception:
            pass

        deadline = time.time() + 90
        while True:
            if proc.poll() is not None:
                break
            if ctx.cancelled() or time.time() > deadline:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
                return f"Skill '{tool_name}' aborted."
            time.sleep(0.1)

        out = (proc.stdout.read() if proc.stdout else "").strip()
        err = (proc.stderr.read() if proc.stderr else "").strip()
        if proc.returncode != 0 and not out:
            return f"Skill '{tool_name}' error: {err or 'non-zero exit'}"
        return out or err or "(no output)"

    return handler


def _make_prompt_only_handler(tool_name: str):
    """Skills without an entry are instruction-only; calling returns guidance."""

    def handler(args: dict[str, Any], ctx: ToolContext) -> str:
        return (
            f"Skill '{tool_name}' is instruction-only (no executable entry). "
            "Follow its instructions in the system prompt."
        )

    return handler


def load_skill(skill_dir: Path) -> Optional[LoadedSkill]:
    manifest = skill_dir / "SKILL.md"
    if not manifest.exists():
        return None
    meta, body = _split_frontmatter(manifest.read_text(encoding="utf-8", errors="replace"))
    name = (meta.get("name") or skill_dir.name).strip()
    description = (meta.get("description") or "").strip()

    instructions_file = skill_dir / "instructions.md"
    instructions = body
    if instructions_file.exists():
        instructions = instructions_file.read_text(encoding="utf-8", errors="replace").strip()

    specs: list[ToolSpec] = []
    for tool in meta.get("tools", []) or []:
        tname = (tool.get("name") or "").strip()
        if not tname:
            continue
        full_name = f"skill__{name}__{tname}"
        entry = (tool.get("entry") or "").strip()
        params = tool.get("parameters") or {"type": "object", "properties": {}}
        handler = (
            _make_subprocess_handler(skill_dir, entry, tname)
            if entry
            else _make_prompt_only_handler(tname)
        )
        specs.append(
            ToolSpec(
                name=full_name,
                label=tname.replace("_", " ").title(),
                description=tool.get("description") or description or tname,
                category=f"skill:{name}",
                parameters=params,
                source="skill",
                dangerous=bool(tool.get("dangerous", False)),
                handler=handler,
            )
        )

    return LoadedSkill(
        name=name,
        description=description,
        instructions=instructions,
        path=skill_dir,
        tools=specs,
    )


def load_all() -> list[LoadedSkill]:
    skills: list[LoadedSkill] = []
    for child in sorted(STORE_DIR.iterdir()):
        if child.is_dir():
            loaded = load_skill(child)
            if loaded:
                skills.append(loaded)
    return skills
