"""MCP server: operate OpsPilot from Claude Desktop, Claude Code or any MCP client.

An agency owner can ask their assistant "which client needs me?", review and approve a
refund (or approve it with a smaller amount), read a trace, check trust before raising an
agent's autonomy, or pull this month's statement for a client.

Run with `opspilot mcp` (stdio). Requires the `mcp` extra: pip install "opspilot[mcp]".
Every tool takes an optional `workspace` (client slug); it defaults to OPSPILOT_WORKSPACE.
"""

from __future__ import annotations

import json
from contextlib import contextmanager

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from opspilot import __version__
from opspilot.autonomy import missions, orchestrator
from opspilot.core import approvals, db, events, ledger, metrics, state, tracing, trust, workspace
from opspilot.demo.templates import ensure_demo_workspaces

READ = ToolAnnotations(readOnlyHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False)

server = MCPServer(
    name="opspilot",
    version=__version__,
    instructions=(
        "OpsPilot runs back-office agents (support, accounts payable, sales) for one or more client "
        "businesses, each in its own workspace. Use these tools to see what the agents did, review and "
        "decide pending approvals, check trust before changing autonomy, and report value per client. "
        "Approving runs a real action (refund, payment, email): show the user the arguments and get "
        "their OK first."
    ),
)


@contextmanager
def client(slug: str | None):
    slug = slug or workspace.default_slug()
    if not workspace.exists(slug):
        raise ValueError(f"unknown workspace '{slug}'; call list_clients")
    with workspace.use(slug):
        yield


@server.tool(annotations=READ)
def list_clients() -> list[dict]:
    """Every client workspace this agency runs."""
    return [{"slug": s, "name": workspace.profile(s).name, "industry": workspace.profile(s).industry}
            for s in workspace.list_slugs()]


@server.tool(annotations=READ)
def agency_overview() -> list[dict]:
    """This month for every client: outcomes, billed, AI cost, value, pending decisions."""
    rows = []
    for slug in workspace.list_slugs():
        with workspace.use(slug):
            s = ledger.summary()
            pending = db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE status = 'pending'")["n"]
            rows.append({"client": s["client"], "slug": slug, "outcomes": s["outcomes"], "billed_usd": s["billed_usd"],
                         "ai_cost_usd": s["ai_cost_usd"], "value_usd": s["value_usd"], "pending": pending})
    return rows


@server.tool(annotations=READ)
def get_metrics(workspace: str | None = None) -> dict:
    """Operating metrics for one client: volume, touchless rate, cost, pending approvals."""
    with client(workspace):
        return metrics.compute()


@server.tool(annotations=READ)
def list_pending_approvals(workspace: str | None = None) -> list[dict]:
    """Actions waiting for a person (mode 'gate') and shadow decisions to calibrate (mode 'shadow')."""
    with client(workspace):
        return approvals.list_approvals("pending")


@server.tool(annotations=WRITE)
def approve_action(approval_id: int, reviewer: str, note: str = "", args_json: str = "",
                   workspace: str | None = None) -> dict:
    """Approve a pending action; it runs at once. To change it first (e.g. a smaller refund), pass the
    edited arguments as a JSON object in args_json. Edits are recorded as a lesson for the agent."""
    with client(workspace):
        return approvals.approve(approval_id, reviewer, note, json.loads(args_json) if args_json else None)


@server.tool(annotations=WRITE)
def reject_action(approval_id: int, reviewer: str, note: str = "", workspace: str | None = None) -> dict:
    """Reject a pending action. It never runs. The note becomes a lesson for the agent."""
    with client(workspace):
        return approvals.reject(approval_id, reviewer, note)


@server.tool(annotations=READ)
def get_run(run_id: int, workspace: str | None = None) -> dict:
    """Full trace of one agent run: every model call and tool call, the outcome, tokens and cost."""
    with client(workspace):
        run = tracing.get_run(run_id)
        if not run:
            raise ValueError(f"run {run_id} not found")
        return run


@server.tool(annotations=READ)
def recent_activity(limit: int = 30, workspace: str | None = None) -> list[dict]:
    """The latest events from one client's activity feed."""
    with client(workspace):
        return events.since(0, limit)


@server.tool(annotations=READ)
def agent_trust(workspace: str | None = None) -> list[dict]:
    """Trust score, evidence and autonomy recommendation for each agent of one client."""
    with client(workspace):
        return trust.all_agents()


@server.tool(annotations=WRITE)
def set_agent_autonomy(agent: str, level: str, workspace: str | None = None) -> dict:
    """Set an agent (support, invoices, leads) to shadow, assisted or autonomous. Check agent_trust first."""
    with client(workspace):
        state.set_autonomy(agent, level)  # type: ignore[arg-type]
        return state.snapshot()


@server.tool(annotations=WRITE)
def submit_message(sender: str, subject: str, body: str, workspace: str | None = None) -> dict:
    """Drop a message into one client's inbox; the autopilot routes and works it."""
    with client(workspace):
        return {"inbound_id": orchestrator.submit(sender, subject, body, source="mcp"), "status": "queued"}


@server.tool(annotations=WRITE)
def run_mission(name: str, workspace: str | None = None) -> str:
    """Run a scheduled mission now: sla_watchdog, payment_run, lead_followup, ops_briefing."""
    with client(workspace):
        if name not in missions.MISSIONS:
            raise ValueError(f"unknown mission; choose from {sorted(missions.MISSIONS)}")
        return missions.run(name)


@server.tool(annotations=READ)
def client_value(month: str = "", workspace: str | None = None) -> dict:
    """One client's month: outcomes billed, AI cost, margin, hours saved, money protected, ROI."""
    with client(workspace):
        return ledger.summary(month or None)


@server.tool(annotations=READ)
def monthly_statement(month: str = "", workspace: str | None = None) -> str:
    """The client's billing statement for a month (YYYY-MM), as Markdown."""
    with client(workspace):
        return ledger.statement_markdown(month or None)


@server.tool(annotations=READ)
def latest_briefing(workspace: str | None = None) -> dict:
    """The most recent operations briefing written by the analyst agent."""
    with client(workspace):
        row = db.query_one("SELECT * FROM briefings ORDER BY id DESC LIMIT 1")
        if not row:
            return {"briefing": None, "note": "No briefing yet; run the ops_briefing mission."}
        return {**row, "content": json.loads(row["content"])}


def main() -> None:
    if not workspace.list_slugs():
        ensure_demo_workspaces()
    for slug in workspace.list_slugs():
        with workspace.use(slug):
            db.init_db()
    server.run("stdio")
