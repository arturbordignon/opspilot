"""Running the work: inbox, cases, runs, approvals, missions, autonomy, live events."""

from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from opspilot import __version__
from opspilot.agents import AGENTS
from opspilot.api import lifecycle
from opspilot.api.deps import Toggle, guard, in_background
from opspilot.autonomy import missions, orchestrator
from opspilot.core import approvals, db, events, metrics, narrate, state, tracing, workspace
from opspilot.core.config import get_settings
from opspilot.demo import live, templates

router = APIRouter(prefix="/api", tags=["operations"])

RECORD_TABLES = {
    "tickets": "SELECT * FROM tickets ORDER BY id DESC",
    "ticket_replies": "SELECT * FROM ticket_replies ORDER BY id DESC",
    "refunds": "SELECT * FROM refunds ORDER BY id DESC",
    "orders": "SELECT * FROM orders ORDER BY ordered_at DESC",
    "invoices": "SELECT * FROM invoices ORDER BY id DESC",
    "payments": "SELECT * FROM payments ORDER BY id DESC",
    "leads": "SELECT * FROM leads ORDER BY id DESC",
    "outbox": "SELECT * FROM outbox ORDER BY id DESC",
    "tasks": "SELECT * FROM tasks ORDER BY id DESC",
    "kb_articles": "SELECT * FROM kb_articles ORDER BY id",
    "audit_log": "SELECT * FROM audit_log ORDER BY id DESC LIMIT 200",
}


@router.get("/health")
def health() -> dict:
    s = get_settings()
    return {"ok": True, "version": __version__, "model": "demo-scripted" if live.enabled() else s.model,
            "effort": s.effort, "demo": live.enabled(),
            "workspace": workspace.current(), "mailbox": str(workspace.mailbox_dir())}


@router.get("/state")
def get_state(request: Request) -> dict:
    pilot = getattr(request.app.state, "pilot", None)
    worker = pilot.status() if pilot else {"alive": False, "inflight": [], "enabled": state.autopilot_enabled()}
    return {**state.snapshot(), "worker": worker}


@router.put("/autopilot")
def put_autopilot(body: Toggle, request: Request) -> dict:
    state.set_autopilot(body.enabled)
    return get_state(request)


class Level(BaseModel):
    level: str


@router.put("/autonomy/{agent}")
def put_autonomy(agent: str, body: Level, request: Request) -> dict:
    guard(state.set_autonomy, agent, body.level)
    return get_state(request)


@router.get("/agents")
def list_agents() -> list[dict]:
    per_agent = metrics.compute()["per_agent"]
    return [{
        "name": spec.name, "description": spec.description, "tools": list(spec.tools),
        "autonomy": state.autonomy(spec.name) if spec.name in state.AGENTS_WITH_AUTONOMY else None,
        "status": narrate.agent_status(spec.name),
        **per_agent.get(spec.name, {"runs": 0, "completed": 0, "touchless": 0}),
    } for spec in AGENTS.values()]


# --- inbox ------------------------------------------------------------------------
@router.get("/scenarios")
def scenarios() -> list[dict]:
    return [{k: c[k] for k in ("id", "title", "sender", "subject", "body")} for c in templates.scenarios()]


class Inbound(BaseModel):
    sender: str = Field(max_length=320)
    subject: str = Field(default="", max_length=300)
    body: str = Field(max_length=20_000)


@router.post("/inbound", status_code=202)
def post_inbound(msg: Inbound) -> dict:
    """Queue a message; the autopilot picks it up on its next tick."""
    return {"inbound_id": orchestrator.submit(msg.sender, msg.subject, msg.body, source="dashboard"),
            "status": "queued", "autopilot": state.autopilot_enabled()}


@router.get("/cases")
def list_cases(limit: int = 20) -> list[dict]:
    """Recent messages as cases, each with its agent's work narrated step by step."""
    return narrate.cases(min(limit, 100))


@router.get("/inbound")
def list_inbound() -> list[dict]:
    return db.query(
        "SELECT i.*, (SELECT COUNT(*) FROM approvals a WHERE a.run_id = i.run_id AND a.status = 'pending') "
        "AS pending FROM inbound i ORDER BY i.id DESC LIMIT 100")


# --- runs and approvals -----------------------------------------------------------
@router.get("/runs")
def list_runs(agent: str | None = None) -> list[dict]:
    sql = ("SELECT id, parent_id, agent, status, channel, input_tokens, output_tokens, cost_usd, "
           "duration_ms, started_at, error FROM runs")
    if agent:
        return db.query(sql + " WHERE agent = ? ORDER BY id DESC LIMIT 200", (agent,))
    return db.query(sql + " ORDER BY id DESC LIMIT 200")


@router.get("/runs/{run_id}")
def get_run(run_id: int) -> dict:
    run = tracing.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


@router.get("/approvals")
def list_approvals(status: str | None = None, mode: str | None = None) -> list[dict]:
    return approvals.list_approvals(status, mode)  # type: ignore[arg-type]


class Decision(BaseModel):
    reviewer: str = "ops.lead"
    note: str = ""
    args: dict | None = None


class Review(BaseModel):
    reviewer: str = "ops.lead"
    agree: bool
    note: str = ""


@router.post("/approvals/{approval_id}/approve")
def approve(approval_id: int, body: Decision) -> dict:
    return guard(approvals.approve, approval_id, body.reviewer, body.note, body.args)


@router.post("/approvals/{approval_id}/reject")
def reject(approval_id: int, body: Decision) -> dict:
    return guard(approvals.reject, approval_id, body.reviewer, body.note)


@router.post("/approvals/{approval_id}/review")
def review(approval_id: int, body: Review) -> dict:
    return guard(approvals.review_shadow, approval_id, body.reviewer, body.agree, body.note)


# --- missions and briefings -------------------------------------------------------
@router.get("/missions")
def list_missions() -> list[dict]:
    return missions.list_missions()


@router.put("/missions/{name}")
def toggle_mission(name: str, body: Toggle) -> list[dict]:
    if name not in missions.MISSIONS:
        raise HTTPException(404, "unknown mission")
    missions.set_enabled(name, body.enabled)
    return missions.list_missions()


@router.post("/missions/{name}/run", status_code=202)
def run_mission(name: str) -> dict:
    if name not in missions.MISSIONS:
        raise HTTPException(404, "unknown mission")
    in_background(missions.run, name)
    return {"started": name}


@router.get("/briefing")
def latest_briefing() -> dict | None:
    row = db.query_one("SELECT * FROM briefings ORDER BY id DESC LIMIT 1")
    return {**row, "content": json.loads(row["content"])} if row else None


# --- metrics, records, events -----------------------------------------------------
@router.get("/metrics")
def get_metrics() -> dict:
    return metrics.compute()


@router.get("/records/{table}")
def records(table: str) -> list[dict]:
    if table not in RECORD_TABLES:
        raise HTTPException(404, "unknown table")
    return db.query(RECORD_TABLES[table])


@router.get("/events")
def list_events(after: int = 0, limit: int = 100) -> list[dict]:
    return events.since(after, limit)


@router.get("/stream")
async def stream(request: Request, after: int = 0) -> StreamingResponse:
    """Server-sent events for the current client: the activity feed, pushed as it happens."""
    slug = workspace.current()

    def fetch(last: int) -> list[dict]:
        with workspace.use(slug):
            return events.since(last, 50)

    async def gen():
        with workspace.use(slug):
            last = after or (events.since(0, 1) or [{"id": 0}])[-1]["id"]
        yield "retry: 2000\n\n"
        started = time.monotonic()
        while (not lifecycle.shutting_down.is_set() and not await request.is_disconnected()
               and time.monotonic() - started < 3600):
            for event in fetch(last):
                last = event["id"]
                yield f"id: {event['id']}\nevent: activity\ndata: {json.dumps(event)}\n\n"
            yield ": keep-alive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/reset")
def reset() -> dict:
    """Restore the current client's template data (demo use)."""
    db.init_db(reset=True)
    events.emit("system", "data restored from the template", level="warning")
    return {"reset": workspace.current()}
