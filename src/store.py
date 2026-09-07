"""SQLite-backed session persistence.

Previously the whole interview lived in React state, so a refresh destroyed it
and nothing could be compared across sessions. Sessions are now written through
to disk on every turn, with an in-memory cache in front for the hot path.

A connection is opened per operation rather than shared, which keeps this safe
under FastAPI's threadpool without any locking.
"""
import json
import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import config
from .interview import Session

log = logging.getLogger("careerpilot.store")

_cache: Dict[str, Session] = {}
_cache_lock = threading.Lock()
_initialised = False

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id           TEXT PRIMARY KEY,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    owner        TEXT DEFAULT '',
    role_title   TEXT DEFAULT '',
    seniority    TEXT DEFAULT '',
    mode         TEXT DEFAULT '',
    status       TEXT DEFAULT 'active',
    score        INTEGER DEFAULT 0,
    answered     INTEGER DEFAULT 0,
    payload      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_owner_created
    ON sessions (owner, created_at DESC);
"""


@contextmanager
def _connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    global _initialised
    if _initialised:
        return
    try:
        with _connect() as conn:
            conn.executescript(SCHEMA)
        _initialised = True
        log.info("Session store ready at %s", config.DB_PATH)
    except sqlite3.Error as exc:
        # An unwritable disk must not take the API down; fall back to memory only.
        log.error("Could not initialise session store (%s). Running in-memory only.", exc)
        _initialised = True


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(session: Session, owner: str = "") -> None:
    with _cache_lock:
        _cache[session.id] = session

    answered = len(session.answered_turns())
    score = int((session.report or {}).get("overall_score", 0) or 0)

    try:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions
                    (id, created_at, updated_at, owner, role_title, seniority, mode,
                     status, score, answered, payload)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    status     = excluded.status,
                    score      = excluded.score,
                    answered   = excluded.answered,
                    payload    = excluded.payload
                """,
                (
                    session.id, session.created_at, _now(), owner,
                    session.role.title, session.role.seniority, session.mode,
                    session.status, score, answered,
                    session.model_dump_json(),
                ),
            )
    except sqlite3.Error as exc:
        log.error("Failed to persist session %s: %s", session.id, exc)


def load(session_id: str) -> Optional[Session]:
    with _cache_lock:
        cached = _cache.get(session_id)
    if cached is not None:
        return cached

    try:
        with _connect() as conn:
            row = conn.execute(
                "SELECT payload FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
    except sqlite3.Error as exc:
        log.error("Failed to load session %s: %s", session_id, exc)
        return None

    if row is None:
        return None
    try:
        session = Session.model_validate(json.loads(row["payload"]))
    except Exception as exc:  # noqa: BLE001
        log.error("Corrupt session payload for %s: %s", session_id, exc)
        return None

    with _cache_lock:
        _cache[session_id] = session
    return session


def list_sessions(owner: str = "", limit: int = 25) -> List[Dict[str, Any]]:
    """Summaries for the history view, newest first."""
    query = (
        "SELECT id, created_at, updated_at, role_title, seniority, mode, status, "
        "score, answered FROM sessions"
    )
    params: List[Any] = []
    if owner:
        query += " WHERE owner = ?"
        params.append(owner)
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(max(1, min(200, limit)))

    try:
        with _connect() as conn:
            return [dict(row) for row in conn.execute(query, params).fetchall()]
    except sqlite3.Error as exc:
        log.error("Failed to list sessions: %s", exc)
        return []


def delete(session_id: str) -> bool:
    with _cache_lock:
        _cache.pop(session_id, None)
    try:
        with _connect() as conn:
            cursor = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            return cursor.rowcount > 0
    except sqlite3.Error as exc:
        log.error("Failed to delete session %s: %s", session_id, exc)
        return False


def progress_trend(owner: str = "", limit: int = 10) -> List[Dict[str, Any]]:
    """Completed-session scores over time, for the 'am I improving' chart."""
    rows = [
        r for r in list_sessions(owner, limit=limit * 3)
        if r["status"] == "finished" and r["score"] > 0
    ]
    rows.reverse()  # oldest first, so the chart reads left to right
    return rows[-limit:]
