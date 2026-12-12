"""MCP server: operate OpsPilot from Claude Desktop, Claude Code or any MCP client.

A manager can ask their assistant "what's waiting for me?", review an approval and approve it,
read a run trace, or raise an agent's autonomy, without opening the dashboard.

Run with `opspilot mcp` (stdio). Requires the `mcp` extra: pip install "opspilot[mcp]".
"""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from opspilot import __version__
from opspilot.autonomy import missions, orchestrator
from opspilot.core import approvals, db, metrics, state, tracing

READ = ToolAnnotations(readOnlyHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False)

server = MCPServer(
    name="opspilot",
    version=__version__,
    instructions=(
        "OpsPilot runs back-office agents (support, accounts payable, sales). Use these tools to see "
        "what the agents did, review and decide pending approvals, and steer autonomy. Approving runs "
        "a real action (refund, payment, email): show the user the arguments and get their OK first."
    ),
)


@server.tool(annotations=READ)
def get_metrics() -> dict:
    """Operating metrics: volume, touchless rate, hours saved, cost, pending approvals."""
    return metrics.compute()


@server.tool(annotations=READ)
def list_pending_approvals() -> list[dict]:
    """Actions agents proposed that are waiting for a person, with the reason and exact arguments."""
    return approvals.list_approvals("pending")


@server.tool(annotations=WRITE)
def approve_action(approval_id: int, reviewer: str, note: str = "") -> dict:
    """Approve a pending action; it runs immediately with the arguments shown in the approval."""
    return approvals.approve(approval_id, reviewer, note)


@server.tool(annotations=WRITE)
def reject_action(approval_id: int, reviewer: str, note: str = "") -> dict:
    """Reject a pending action. It never runs."""
    return approvals.reject(approval_id, reviewer, note)


@server.tool(annotations=READ)
def get_run(run_id: int) -> dict:
    """Full trace of one agent run: every model call and tool call, the outcome, tokens and cost."""
    run = tracing.get_run(run_id)
    if not run:
        raise ValueError(f"run {run_id} not found")
    return run


@server.tool(annotations=READ)
def recent_activity(limit: int = 30) -> list[dict]:
    """The latest events from the activity feed."""
    from opspilot.core import events

    return events.since(0, limit)


@server.tool(annotations=WRITE)
def submit_message(sender: str, subject: str, body: str) -> dict:
    """Drop a message into the inbox; the autopilot routes and works it."""
    return {"inbound_id": orchestrator.submit(sender, subject, body, source="mcp"), "status": "queued"}


@server.tool(annotations=WRITE)
def set_agent_autonomy(agent: str, level: str) -> dict:
    """Set an agent (support, invoices, leads) to shadow, assisted or autonomous."""
    state.set_autonomy(agent, level)  # type: ignore[arg-type]
    return state.snapshot()


@server.tool(annotations=WRITE)
def run_mission(name: str) -> str:
    """Run a scheduled mission now: sla_watchdog, payment_run, lead_followup, ops_briefing."""
    if name not in missions.MISSIONS:
        raise ValueError(f"unknown mission; choose from {sorted(missions.MISSIONS)}")
    return missions.run(name)


@server.tool(annotations=READ)
def latest_briefing() -> dict:
    """The most recent operations briefing written by the analyst agent."""
    row = db.query_one("SELECT * FROM briefings ORDER BY id DESC LIMIT 1")
    if not row:
        return {"briefing": None, "note": "No briefing yet; run the ops_briefing mission."}
    return {**row, "content": json.loads(row["content"])}


def main() -> None:
    db.init_db()
    server.run("stdio")
