"""Lightweight persistent memory.

- SQLite for conversation threads/messages (durable, queryable) with optional meta JSON.
- Per-session markdown/JSON notes (short-term session memory).
- Global long-term notes/facts shared across all sessions.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from core.config import DATA_DIR
from core.schemas import Message

DB_PATH = DATA_DIR / "memory.db"
SESSIONS_DIR = DATA_DIR / "sessions"
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

GLOBAL_ID = "__global__"
LONGTERM_MD = DATA_DIR / "longterm.md"
LONGTERM_JSON = DATA_DIR / "longterm.json"

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute(
            """CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                ts REAL NOT NULL,
                meta TEXT
            )"""
        )
        _conn.execute(
            """CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT,
                created REAL,
                updated REAL
            )"""
        )
        _conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_msg_session ON messages(session_id, ts)"
        )
        # Migrate older DBs that lack the meta column.
        cols = {
            r[1] for r in _conn.execute("PRAGMA table_info(messages)").fetchall()
        }
        if "meta" not in cols:
            _conn.execute("ALTER TABLE messages ADD COLUMN meta TEXT")
        _conn.commit()
    return _conn


def ensure_session(session_id: str, title: str = "") -> None:
    with _lock:
        db = _db()
        now = time.time()
        db.execute(
            "INSERT OR IGNORE INTO sessions(id, title, created, updated) VALUES (?,?,?,?)",
            (session_id, title, now, now),
        )
        db.commit()


def new_session(title: str = "") -> str:
    sid = f"sess-{uuid.uuid4().hex[:12]}"
    ensure_session(sid, title or "New session")
    return sid


def append(
    session_id: str,
    role: str,
    content: str,
    meta: dict[str, Any] | None = None,
) -> int | None:
    if not content and not meta:
        return None
    with _lock:
        db = _db()
        now = time.time()
        meta_json = json.dumps(meta, ensure_ascii=False) if meta else None
        cur = db.execute(
            "INSERT INTO messages(session_id, role, content, ts, meta) VALUES (?,?,?,?,?)",
            (session_id, role, content or "", now, meta_json),
        )
        db.execute(
            "INSERT OR IGNORE INTO sessions(id, title, created, updated) VALUES (?,?,?,?)",
            (session_id, "New chat", now, now),
        )
        db.execute("UPDATE sessions SET updated=? WHERE id=?", (now, session_id))
        # Title from first user message when still default.
        if role == "user" and content:
            row = db.execute(
                "SELECT title FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
            if row and (
                not row[0]
                or row[0] in ("New session", "New chat", session_id)
                or str(row[0]).startswith("sess-")
            ):
                title = " ".join(content.split())[:60]
                db.execute(
                    "UPDATE sessions SET title=? WHERE id=?",
                    (title, session_id),
                )
        db.commit()
        return int(cur.lastrowid) if cur.lastrowid else None


def history(session_id: str, limit: int = 20) -> list[Message]:
    with _lock:
        db = _db()
        rows = db.execute(
            "SELECT role, content FROM messages WHERE session_id=? ORDER BY ts DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    rows.reverse()
    return [Message(role=r[0], content=r[1]) for r in rows if r[0] in ("user", "assistant")]


def list_messages(session_id: str, limit: int = 500) -> list[dict[str, Any]]:
    """Full message rows (including meta) for UI hydrate / audit."""
    with _lock:
        db = _db()
        rows = db.execute(
            "SELECT id, role, content, ts, meta FROM messages "
            "WHERE session_id=? ORDER BY ts ASC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        meta: dict[str, Any] = {}
        if r[4]:
            try:
                meta = json.loads(r[4])
            except Exception:
                meta = {}
        out.append(
            {
                "id": f"db-{r[0]}",
                "role": r[1],
                "content": r[2] or "",
                "timestamp": r[3],
                **{k: v for k, v in meta.items() if k not in ("id", "role", "content", "timestamp")},
            }
        )
    return out


def clear(session_id: str, *, keep_notes: bool = False) -> None:
    with _lock:
        db = _db()
        db.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
        db.commit()
    if keep_notes:
        return
    md = SESSIONS_DIR / f"{session_id}.md"
    js = SESSIONS_DIR / f"{session_id}.json"
    for p in (md, js):
        if p.exists():
            try:
                p.unlink()
            except Exception:
                pass


def clear_messages_only(session_id: str) -> None:
    """Clear short-term conversation/audit for a session; keep session notes."""
    clear(session_id, keep_notes=True)


def list_threads(limit: int = 50) -> list[dict[str, Any]]:
    """List conversations that have at least one stored message (ChatGPT-style)."""
    with _lock:
        db = _db()
        # Drop empty shells left by older builds / accidental ensure_session.
        db.execute(
            """
            DELETE FROM sessions
            WHERE id != ?
              AND NOT EXISTS (
                SELECT 1 FROM messages m WHERE m.session_id = sessions.id
              )
            """,
            (GLOBAL_ID,),
        )
        db.commit()
        rows = db.execute(
            """
            SELECT s.id, s.title, s.created, s.updated
            FROM sessions s
            WHERE s.id != ?
              AND EXISTS (
                SELECT 1 FROM messages m WHERE m.session_id = s.id
              )
            ORDER BY s.updated DESC
            LIMIT ?
            """,
            (GLOBAL_ID, limit),
        ).fetchall()
    return [
        {
            "id": r[0],
            "title": r[1] or "New chat",
            "created": r[2],
            "updated": r[3],
        }
        for r in rows
    ]


def delete_session(session_id: str) -> None:
    clear(session_id, keep_notes=False)
    with _lock:
        db = _db()
        db.execute("DELETE FROM sessions WHERE id=?", (session_id,))
        db.commit()


def rename_session(session_id: str, title: str) -> None:
    ensure_session(session_id, title)
    with _lock:
        db = _db()
        now = time.time()
        db.execute(
            "UPDATE sessions SET title=?, updated=? WHERE id=?",
            (title[:120], now, session_id),
        )
        db.commit()


# --------------------------------------------------------------------------- #
# Markdown / JSON per-session notes (session-scoped short-term notes)
# --------------------------------------------------------------------------- #
def notes_markdown(session_id: str) -> str:
    p = SESSIONS_DIR / f"{session_id}.md"
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def set_notes_markdown(session_id: str, text: str) -> None:
    (SESSIONS_DIR / f"{session_id}.md").write_text(text, encoding="utf-8")


def facts(session_id: str) -> dict[str, Any]:
    p = SESSIONS_DIR / f"{session_id}.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def set_facts(session_id: str, data: dict[str, Any]) -> None:
    (SESSIONS_DIR / f"{session_id}.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


# --------------------------------------------------------------------------- #
# Global long-term memory
# --------------------------------------------------------------------------- #
def longterm_notes() -> str:
    return (
        LONGTERM_MD.read_text(encoding="utf-8", errors="replace")
        if LONGTERM_MD.exists()
        else ""
    )


def set_longterm_notes(text: str) -> None:
    LONGTERM_MD.write_text(text or "", encoding="utf-8")


def longterm_facts() -> dict[str, Any]:
    if LONGTERM_JSON.exists():
        try:
            return json.loads(LONGTERM_JSON.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def set_longterm_facts(data: dict[str, Any]) -> None:
    LONGTERM_JSON.write_text(
        json.dumps(data or {}, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def get_longterm() -> dict[str, Any]:
    return {"notes": longterm_notes(), "facts": longterm_facts()}


def set_longterm(*, notes: str | None = None, facts_data: dict[str, Any] | None = None) -> dict[str, Any]:
    if notes is not None:
        set_longterm_notes(notes)
    if facts_data is not None:
        set_longterm_facts(facts_data)
    return get_longterm()


def append_longterm_note(note: str) -> str:
    note = (note or "").strip().lstrip("-•* ").strip()
    if not note:
        return ""
    existing = longterm_notes()
    needle = note.lower()
    for ln in existing.splitlines():
        cleaned = ln.strip().lstrip("-•* ").strip().lower()
        if cleaned == needle or (cleaned and (needle in cleaned or cleaned in needle)):
            return note  # already stored
    line = f"- {note}"
    updated = (existing + ("\n" if existing else "") + line).strip()
    set_longterm_notes(updated)
    return note


def merge_longterm_facts(updates: dict[str, Any]) -> dict[str, Any]:
    merged = dict(longterm_facts())
    for k, v in (updates or {}).items():
        key = str(k).strip()[:64]
        if key:
            merged[key] = v
    set_longterm_facts(merged)
    return merged
