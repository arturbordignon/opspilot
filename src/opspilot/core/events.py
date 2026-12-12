"""Activity feed: one line per thing the system did, streamed live to the dashboard."""

from __future__ import annotations

from typing import Literal

from opspilot.core import db

Level = Literal["info", "success", "warning", "error"]


def emit(kind: str, message: str, *, agent: str | None = None, ref: str | None = None,
         level: Level = "info") -> int:
    return db.execute(
        "INSERT INTO events (kind, level, agent, message, ref) VALUES (?,?,?,?,?)",
        (kind, level, agent, message, ref),
    )


def since(after_id: int = 0, limit: int = 100) -> list[dict]:
    if after_id:
        return db.query("SELECT * FROM events WHERE id > ? ORDER BY id LIMIT ?", (after_id, limit))
    rows = db.query("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))
    return rows[::-1]
