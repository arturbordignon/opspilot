"""Run and step records: every model call and tool call is stored, with tokens, cost and time.

This is the audit trail a client's ops lead reads when asking "why did the agent do that?".
"""

from __future__ import annotations

import json
import time
from typing import Any

from opspilot.core import db


def _dump(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, default=str, ensure_ascii=False)


class RunTrace:
    def __init__(self, agent: str, input_text: str, parent_id: int | None = None, channel: str = ""):
        self.agent = agent
        self.started = time.monotonic()
        self.idx = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cost = 0.0
        self.run_id = db.execute(
            "INSERT INTO runs (parent_id, agent, status, channel, input) VALUES (?,?,?,?,?)",
            (parent_id, agent, "running", channel, input_text),
        )

    def step(
        self, kind: str, name: str, input: Any = None, output: Any = None, *, is_error: bool = False,
        input_tokens: int = 0, output_tokens: int = 0, duration_ms: int = 0, cost: float = 0.0,
    ) -> None:
        self.idx += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.cost += cost
        db.execute(
            "INSERT INTO steps (run_id, idx, kind, name, input, output, is_error, input_tokens, "
            "output_tokens, duration_ms) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (self.run_id, self.idx, kind, name, _dump(input), _dump(output), int(is_error),
             input_tokens, output_tokens, duration_ms),
        )

    def finish(self, status: str, outcome: dict | None = None, error: str | None = None) -> None:
        duration = int((time.monotonic() - self.started) * 1000)
        db.execute(
            "UPDATE runs SET status = ?, outcome = ?, error = ?, input_tokens = ?, output_tokens = ?, "
            "cost_usd = ?, duration_ms = ?, ended_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?",
            (status, _dump(outcome) if outcome is not None else None, error, self.input_tokens,
             self.output_tokens, round(self.cost, 6), duration, self.run_id),
        )


def get_run(run_id: int) -> dict | None:
    run = db.query_one("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not run:
        return None
    run["outcome"] = json.loads(run["outcome"]) if run["outcome"] else None
    run["steps"] = db.query("SELECT * FROM steps WHERE run_id = ? ORDER BY idx", (run_id,))
    run["children"] = db.query("SELECT id, agent, status FROM runs WHERE parent_id = ?", (run_id,))
    run["approvals"] = db.query("SELECT * FROM approvals WHERE run_id = ?", (run_id,))
    return run
