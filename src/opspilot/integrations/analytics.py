"""Read-only tools for the analyst agent."""

from __future__ import annotations

from pydantic import BaseModel, Field

from opspilot.core import db, metrics
from opspilot.core.tools import ToolContext, tool


class Snapshot(BaseModel):
    pass


@tool("get_ops_snapshot", "Current operating metrics: volume, touchless rate, cost, hours saved, per agent.")
def get_ops_snapshot(args: Snapshot, ctx: ToolContext) -> dict:
    return metrics.compute()


class ListOpen(BaseModel):
    limit: int = Field(20, ge=1, le=100)


@tool("list_open_work", "Everything waiting on people: pending approvals, open tasks, invoices on hold, failures.")
def list_open_work(args: ListOpen, ctx: ToolContext) -> dict:
    return {
        "pending_approvals": db.query(
            "SELECT id, agent, tool, reason, created_at FROM approvals WHERE status = 'pending' "
            "ORDER BY id DESC LIMIT ?", (args.limit,)),
        "open_tasks": db.query(
            "SELECT id, title, assignee, related, created_at FROM tasks WHERE status = 'open' "
            "ORDER BY id DESC LIMIT ?", (args.limit,)),
        "invoices_on_hold": db.query(
            "SELECT id, vendor_id, invoice_number, total, notes FROM invoices WHERE status = 'on_hold' LIMIT ?",
            (args.limit,)),
        "failed_runs": db.query(
            "SELECT id, agent, error, started_at FROM runs WHERE status != 'completed' AND status != 'running' "
            "ORDER BY id DESC LIMIT ?", (args.limit,)),
        "recent_outcomes": db.query(
            "SELECT id, agent, outcome FROM runs WHERE status = 'completed' AND agent != 'router' "
            "ORDER BY id DESC LIMIT ?", (args.limit,)),
    }
