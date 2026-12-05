import json
import secrets
import time
import uuid
from contextlib import asynccontextmanager

import aiosqlite

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    token TEXT NOT NULL,
    problem_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    started_at REAL NOT NULL,
    ended_at REAL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    turn_id TEXT,
    interrupted INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS code_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    code TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS hint_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    level INTEGER NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS guardrail_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    session_id TEXT PRIMARY KEY,
    json TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
CREATE INDEX IF NOT EXISTS idx_snapshots_session ON code_snapshots(session_id, id);
"""


@asynccontextmanager
async def conn():
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        yield db


async def init_db() -> None:
    async with conn() as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.executescript(SCHEMA)
        await db.commit()


async def create_session(problem_id: str) -> dict:
    s = {
        "id": uuid.uuid4().hex,
        "token": secrets.token_urlsafe(24),
        "problem_id": problem_id,
        "status": "active",
        "started_at": time.time(),
        "ended_at": None,
    }
    async with conn() as db:
        await db.execute(
            "INSERT INTO sessions (id, token, problem_id, status, started_at) "
            "VALUES (?, ?, ?, 'active', ?)",
            (s["id"], s["token"], problem_id, s["started_at"]),
        )
        await db.commit()
    return s


async def get_session(session_id: str) -> dict | None:
    async with conn() as db:
        cur = await db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
        row = await cur.fetchone()
    return dict(row) if row else None


async def end_session(session_id: str) -> None:
    async with conn() as db:
        await db.execute(
            "UPDATE sessions SET status = 'ended', ended_at = ? "
            "WHERE id = ? AND status = 'active'",
            (time.time(), session_id),
        )
        await db.commit()


async def add_message(
    session_id: str,
    role: str,
    content: str,
    turn_id: str | None = None,
    interrupted: bool = False,
) -> None:
    async with conn() as db:
        await db.execute(
            "INSERT INTO messages (session_id, role, content, turn_id, interrupted, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, role, content, turn_id, int(interrupted), time.time()),
        )
        await db.commit()


async def list_messages(session_id: str) -> list[dict]:
    async with conn() as db:
        cur = await db.execute(
            "SELECT role, content, interrupted, created_at FROM messages "
            "WHERE session_id = ? ORDER BY id",
            (session_id,),
        )
        return [dict(r) for r in await cur.fetchall()]


async def add_snapshot(session_id: str, code: str) -> None:
    async with conn() as db:
        await db.execute(
            "INSERT INTO code_snapshots (session_id, code, created_at) VALUES (?, ?, ?)",
            (session_id, code, time.time()),
        )
        await db.commit()


async def latest_snapshot(session_id: str) -> str | None:
    async with conn() as db:
        cur = await db.execute(
            "SELECT code FROM code_snapshots WHERE session_id = ? ORDER BY id DESC LIMIT 1",
            (session_id,),
        )
        row = await cur.fetchone()
    return row["code"] if row else None


async def recent_snapshots(session_id: str, limit: int = 8) -> list[dict]:
    """Newest `limit` snapshots, returned oldest first."""
    async with conn() as db:
        cur = await db.execute(
            "SELECT code, created_at FROM code_snapshots WHERE session_id = ? "
            "ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        )
        rows = [dict(r) for r in await cur.fetchall()]
    return rows[::-1]


async def add_hint_event(session_id: str, level: int) -> None:
    async with conn() as db:
        await db.execute(
            "INSERT INTO hint_events (session_id, level, created_at) VALUES (?, ?, ?)",
            (session_id, level, time.time()),
        )
        await db.commit()


async def max_hint_level(session_id: str) -> int:
    async with conn() as db:
        cur = await db.execute("SELECT MAX(level) AS m FROM hint_events WHERE session_id = ?", (session_id,))
        row = await cur.fetchone()
    return int(row["m"] or 0)


async def add_guardrail_event(session_id: str, kind: str, detail: str) -> None:
    async with conn() as db:
        await db.execute(
            "INSERT INTO guardrail_events (session_id, kind, detail, created_at) VALUES (?, ?, ?, ?)",
            (session_id, kind, detail[:300], time.time()),
        )
        await db.commit()


async def all_snapshots(session_id: str) -> list[dict]:
    async with conn() as db:
        cur = await db.execute(
            "SELECT code, created_at FROM code_snapshots WHERE session_id = ? ORDER BY id", (session_id,))
        return [dict(r) for r in await cur.fetchall()]


async def hint_levels(session_id: str) -> list[int]:
    async with conn() as db:
        cur = await db.execute("SELECT level FROM hint_events WHERE session_id = ? ORDER BY id", (session_id,))
        return [int(r["level"]) for r in await cur.fetchall()]


async def guardrail_events(session_id: str) -> list[dict]:
    async with conn() as db:
        cur = await db.execute(
            "SELECT kind, detail FROM guardrail_events WHERE session_id = ? ORDER BY id", (session_id,))
        return [dict(r) for r in await cur.fetchall()]


async def get_report(session_id: str) -> dict | None:
    async with conn() as db:
        cur = await db.execute("SELECT json FROM reports WHERE session_id = ?", (session_id,))
        row = await cur.fetchone()
    return json.loads(row["json"]) if row else None


async def save_report(session_id: str, report: dict) -> None:
    async with conn() as db:
        await db.execute(
            "INSERT OR REPLACE INTO reports (session_id, json, created_at) VALUES (?, ?, ?)",
            (session_id, json.dumps(report), time.time()),
        )
        await db.commit()
