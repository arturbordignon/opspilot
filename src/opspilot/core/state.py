"""Runtime switches an operator changes from the dashboard: autopilot on/off and how much
autonomy each agent has.

Autonomy levels are the trust ramp an FDE walks a client through:
- shadow: the agent decides and records what it would do; no write action runs.
- assisted: actions within policy run; risky ones wait for a person.
- autonomous: wider limits; only hard limits (and fraud signals) wait for a person.
"""

from __future__ import annotations

import json
from typing import Literal

from opspilot.core import db, events

Autonomy = Literal["shadow", "assisted", "autonomous"]
LEVELS: tuple[Autonomy, ...] = ("shadow", "assisted", "autonomous")
AGENTS_WITH_AUTONOMY = ("support", "invoices", "leads")
DEFAULTS = {"autopilot": True, **{f"autonomy.{a}": "assisted" for a in AGENTS_WITH_AUTONOMY}}


def get(key: str):
    row = db.query_one("SELECT value FROM kv WHERE key = ?", (key,))
    return json.loads(row["value"]) if row else DEFAULTS.get(key)


def put(key: str, value) -> None:
    db.execute(
        "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value)),
    )


def autonomy(agent: str) -> Autonomy:
    return get(f"autonomy.{agent}") or "assisted"


def set_autonomy(agent: str, level: Autonomy) -> None:
    if agent not in AGENTS_WITH_AUTONOMY or level not in LEVELS:
        raise ValueError(f"invalid autonomy {agent}={level}")
    put(f"autonomy.{agent}", level)
    events.emit("autonomy", f"{agent} agent set to {level}", agent=agent, level="warning")


def autopilot_enabled() -> bool:
    return bool(get("autopilot"))


def set_autopilot(enabled: bool) -> None:
    put("autopilot", enabled)
    events.emit("autopilot", "Autopilot engaged" if enabled else "Autopilot paused",
                level="success" if enabled else "warning")


def snapshot() -> dict:
    return {
        "autopilot": autopilot_enabled(),
        "autonomy": {a: autonomy(a) for a in AGENTS_WITH_AUTONOMY},
    }
