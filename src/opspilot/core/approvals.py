"""Human-in-the-loop approval queue.

A gated tool call is stored, not run. The agent is told the action is pending and finishes
its work. A person approves or rejects later; approval re-validates and then runs the exact
arguments the agent proposed, so what was reviewed is what executes.
"""

from __future__ import annotations

import json

from opspilot.core import db, events
from opspilot.core.config import get_settings
from opspilot.core.tools import ToolContext, ToolError, get_tool


def request(run_id: int | None, agent: str, tool: str, args: dict, reason: str) -> int:
    approval_id = db.execute(
        "INSERT INTO approvals (run_id, agent, tool, args, reason) VALUES (?,?,?,?,?)",
        (run_id, agent, tool, json.dumps(args, default=str), reason),
    )
    db.audit(f"agent:{agent}", "approval.requested", {"approval_id": approval_id, "tool": tool})
    return approval_id


def list_approvals(status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM approvals"
    rows = db.query(sql + " WHERE status = ? ORDER BY id DESC", (status,)) if status else db.query(
        sql + " ORDER BY id DESC"
    )
    for row in rows:
        row["args"] = json.loads(row["args"])
    return rows


def _pending(approval_id: int) -> dict:
    row = db.query_one("SELECT * FROM approvals WHERE id = ?", (approval_id,))
    if not row:
        raise ToolError(f"Approval {approval_id} not found.")
    if row["status"] != "pending":
        raise ToolError(f"Approval {approval_id} is already {row['status']}.")
    return row


def approve(approval_id: int, reviewer: str, note: str = "") -> dict:
    row = _pending(approval_id)
    tool = get_tool(row["tool"])
    args = tool.input_model.model_validate_json(row["args"])
    ctx = ToolContext(row["run_id"], row["agent"], get_settings(), actor=f"human:{reviewer}")
    try:
        if tool.precheck:
            tool.precheck(args, ctx)
        result = tool.fn(args, ctx)
        status = "executed"
    except ToolError as exc:
        result, status = {"error": str(exc)}, "failed"
    db.execute(
        "UPDATE approvals SET status = ?, result = ?, decided_by = ?, note = ?, "
        "decided_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?",
        (status, json.dumps(result, default=str), reviewer, note, approval_id),
    )
    db.audit(f"human:{reviewer}", f"approval.{status}", {"approval_id": approval_id, "tool": row["tool"]})
    events.emit("decision", f"{reviewer} approved {row['tool']} ({status})", agent=row["agent"],
                ref=f"approval:{approval_id}", level="success" if status == "executed" else "error")
    return {"approval_id": approval_id, "status": status, "result": result}


def reject(approval_id: int, reviewer: str, note: str = "") -> dict:
    row = _pending(approval_id)
    db.execute(
        "UPDATE approvals SET status = 'rejected', decided_by = ?, note = ?, "
        "decided_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?",
        (reviewer, note, approval_id),
    )
    db.audit(f"human:{reviewer}", "approval.rejected", {"approval_id": approval_id, "tool": row["tool"]})
    events.emit("decision", f"{reviewer} rejected {row['tool']}", agent=row["agent"],
                ref=f"approval:{approval_id}", level="warning")
    return {"approval_id": approval_id, "status": "rejected"}
