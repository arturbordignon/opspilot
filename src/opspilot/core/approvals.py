"""Human-in-the-loop decisions.

Two kinds of review share one queue:

- **Gate** (mode 'gate'): a risky action the agent proposed. Nothing has happened. Approving
  re-checks the business rules and runs the exact arguments shown, or the reviewer's edited
  version of them. Rejecting means it never runs.
- **Shadow** (mode 'shadow'): an action an agent in shadow mode only recorded. The reviewer
  says whether they agree. It never runs either way; it calibrates trust before the agent
  is allowed to act.

Every rejection, edit or disagreement becomes a lesson for the agent, and feeds the trust
engine's circuit breaker.
"""

from __future__ import annotations

import json
from typing import Literal

from pydantic import ValidationError

from opspilot.core import db, events, lessons
from opspilot.core.config import get_settings
from opspilot.core.tools import ToolContext, ToolError, get_tool

Mode = Literal["gate", "shadow"]


def request(run_id: int | None, agent: str, tool: str, args: dict, reason: str, mode: Mode = "gate") -> int:
    approval_id = db.execute(
        "INSERT INTO approvals (run_id, agent, tool, args, reason, mode) VALUES (?,?,?,?,?,?)",
        (run_id, agent, tool, json.dumps(args, default=str), reason, mode),
    )
    db.audit(f"agent:{agent}", f"{mode}.requested", {"approval_id": approval_id, "tool": tool})
    return approval_id


def list_approvals(status: str | None = None, mode: Mode | None = None) -> list[dict]:
    clauses, params = [], []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if mode:
        clauses.append("mode = ?")
        params.append(mode)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = db.query(f"SELECT * FROM approvals{where} ORDER BY id DESC", tuple(params))
    for row in rows:
        row["args"] = json.loads(row["args"])
        row["original_args"] = json.loads(row["original_args"]) if row["original_args"] else None
    return rows


def _pending(approval_id: int, mode: Mode) -> dict:
    row = db.query_one("SELECT * FROM approvals WHERE id = ?", (approval_id,))
    if not row:
        raise ToolError(f"Approval {approval_id} not found.")
    if row["mode"] != mode:
        raise ToolError(f"Approval {approval_id} is a {row['mode']} review.")
    if row["status"] != "pending":
        raise ToolError(f"Approval {approval_id} is already {row['status']}.")
    return row


def _close(approval_id: int, status: str, reviewer: str, note: str, result=None, original=None) -> None:
    db.execute(
        "UPDATE approvals SET status = ?, result = ?, decided_by = ?, note = ?, original_args = ?, "
        "decided_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?",
        (status, json.dumps(result, default=str) if result is not None else None, reviewer, note,
         json.dumps(original, default=str) if original is not None else None, approval_id),
    )


def approve(approval_id: int, reviewer: str, note: str = "", args: dict | None = None) -> dict:
    """Run the proposed action, or the reviewer's edited version of it."""
    row = _pending(approval_id, "gate")
    tool = get_tool(row["tool"])
    proposed = json.loads(row["args"])
    edited = args is not None and args != proposed
    try:
        parsed = tool.input_model.model_validate(args if edited else proposed)
    except ValidationError as exc:
        raise ToolError(f"Edited arguments are invalid: {exc.errors(include_url=False)}") from exc

    from opspilot.core import policy

    ctx = ToolContext(row["run_id"], row["agent"], get_settings(), actor=f"human:{reviewer}",
                      policy=policy.active())
    try:
        if tool.precheck:
            tool.precheck(parsed, ctx)
        result, status = tool.fn(parsed, ctx), "executed"
    except ToolError as exc:
        result, status = {"error": str(exc)}, "failed"

    if edited:
        db.execute("UPDATE approvals SET args = ? WHERE id = ?", (parsed.model_dump_json(), approval_id))
    _close(approval_id, status, reviewer, note, result, original=proposed if edited else None)
    db.audit(f"human:{reviewer}", f"approval.{status}", {"approval_id": approval_id, "edited": edited})
    what = lessons.describe(row["tool"], parsed.model_dump())
    events.emit("decision", f"{reviewer} approved {what}{' with changes' if edited else ''} ({status})",
                agent=row["agent"], ref=f"approval:{approval_id}",
                level="success" if status == "executed" else "error")

    if edited:
        changed = {k: (proposed.get(k), v) for k, v in parsed.model_dump().items() if proposed.get(k) != v}
        summary = "; ".join(f"{k} {a} → {b}" for k, (a, b) in changed.items())
        lessons.record(row["agent"], "edit", f"proposing {lessons.describe(row['tool'], proposed)}",
                       f"The reviewer changed {summary}." + (f" Reason: {note}" if note else ""),
                       approval_id=approval_id, run_id=row["run_id"])
    return {"approval_id": approval_id, "status": status, "result": result, "edited": edited}


def reject(approval_id: int, reviewer: str, note: str = "") -> dict:
    row = _pending(approval_id, "gate")
    _close(approval_id, "rejected", reviewer, note)
    db.audit(f"human:{reviewer}", "approval.rejected", {"approval_id": approval_id, "tool": row["tool"]})
    what = lessons.describe(row["tool"], json.loads(row["args"]))
    events.emit("decision", f"{reviewer} rejected {what}", agent=row["agent"],
                ref=f"approval:{approval_id}", level="warning")
    if note.strip():
        lessons.record(row["agent"], "rejection", f"proposing {what}", f"Don't. {note}",
                       approval_id=approval_id, run_id=row["run_id"])
    _after_negative(row["agent"])
    return {"approval_id": approval_id, "status": "rejected"}


def review_shadow(approval_id: int, reviewer: str, agree: bool, note: str = "") -> dict:
    """Say whether a shadow-mode decision was right. Nothing is ever executed."""
    row = _pending(approval_id, "shadow")
    status = "agreed" if agree else "disagreed"
    _close(approval_id, status, reviewer, note)
    what = lessons.describe(row["tool"], json.loads(row["args"]))
    events.emit("calibration", f"{reviewer} {status} with shadow decision {what}", agent=row["agent"],
                ref=f"approval:{approval_id}", level="success" if agree else "warning")
    if not agree:
        if note.strip():
            lessons.record(row["agent"], "shadow", f"deciding {what}", note,
                           approval_id=approval_id, run_id=row["run_id"])
        _after_negative(row["agent"])
    return {"approval_id": approval_id, "status": status}


def _after_negative(agent: str) -> None:
    from opspilot.core import trust

    trust.check_circuit_breaker(agent)
