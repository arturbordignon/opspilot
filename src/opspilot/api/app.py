"""HTTP API, live event stream, A2A endpoint and the mission-control dashboard."""

from __future__ import annotations

import asyncio
import json
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from opspilot import __version__
from opspilot.agents import AGENTS
from opspilot.autonomy import missions, orchestrator
from opspilot.core import approvals, db, events, metrics, state, tracing
from opspilot.core.config import get_settings
from opspilot.core.tools import ToolError
from opspilot.evals import load_cases
from opspilot.protocols.a2a_server import router as a2a_router

WEB = Path(__file__).resolve().parent.parent / "web"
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
    "audit_log": "SELECT * FROM audit_log ORDER BY id DESC LIMIT 200",
}
pilot = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global pilot
    db.init_db()
    if os.environ.get("OPSPILOT_AUTOPILOT", "1") != "0":
        from opspilot.autonomy.autopilot import Autopilot

        pilot = Autopilot()
        pilot.start()
    yield
    if pilot:
        pilot.stop()


app = FastAPI(title="OpsPilot", version=__version__, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=WEB), name="static")
app.include_router(a2a_router)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


# --- system state -----------------------------------------------------------------
@app.get("/api/health")
def health() -> dict:
    s = get_settings()
    return {
        "ok": True, "version": __version__, "model": s.model, "effort": s.effort,
        "limits": {"refund": s.auto_refund_limit, "autonomous_refund": s.autonomous_refund_limit,
                   "autonomous_pay": s.autonomous_pay_limit},
        "mailbox": str(s.mailbox_dir),
    }


@app.get("/api/state")
def get_state() -> dict:
    return {**state.snapshot(), "worker": pilot.status() if pilot else {"alive": False, "inflight": []}}


class Toggle(BaseModel):
    enabled: bool


@app.put("/api/autopilot")
def put_autopilot(body: Toggle) -> dict:
    state.set_autopilot(body.enabled)
    return get_state()


class Level(BaseModel):
    level: str


@app.put("/api/autonomy/{agent}")
def put_autonomy(agent: str, body: Level) -> dict:
    try:
        state.set_autonomy(agent, body.level)  # type: ignore[arg-type]
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return get_state()


@app.get("/api/agents")
def list_agents() -> list[dict]:
    per_agent = metrics.compute()["per_agent"]
    return [{
        "name": spec.name, "description": spec.description, "tools": list(spec.tools),
        "autonomy": state.autonomy(spec.name) if spec.name in state.AGENTS_WITH_AUTONOMY else None,
        **per_agent.get(spec.name, {"runs": 0, "completed": 0, "touchless": 0}),
    } for spec in AGENTS.values()]


# --- inbox ------------------------------------------------------------------------
@app.get("/api/scenarios")
def scenarios() -> list[dict]:
    return [{k: c[k] for k in ("id", "title", "sender", "subject", "body")} for c in load_cases()]


class Inbound(BaseModel):
    sender: str
    subject: str
    body: str


@app.post("/api/inbound", status_code=202)
def post_inbound(msg: Inbound) -> dict:
    """Queue a message; the autopilot picks it up on its next tick."""
    return {"inbound_id": orchestrator.submit(msg.sender, msg.subject, msg.body, source="dashboard"),
            "status": "queued", "autopilot": state.autopilot_enabled()}


@app.get("/api/inbound")
def list_inbound() -> list[dict]:
    return db.query(
        "SELECT i.*, (SELECT COUNT(*) FROM approvals a WHERE a.run_id = i.run_id AND a.status = 'pending') "
        "AS pending FROM inbound i ORDER BY i.id DESC LIMIT 100"
    )


# --- runs and approvals -----------------------------------------------------------
@app.get("/api/runs")
def list_runs(agent: str | None = None) -> list[dict]:
    sql = ("SELECT id, parent_id, agent, status, channel, input_tokens, output_tokens, cost_usd, "
           "duration_ms, started_at, error FROM runs")
    if agent:
        return db.query(sql + " WHERE agent = ? ORDER BY id DESC LIMIT 200", (agent,))
    return db.query(sql + " ORDER BY id DESC LIMIT 200")


@app.get("/api/runs/{run_id}")
def get_run(run_id: int) -> dict:
    run = tracing.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


@app.get("/api/approvals")
def list_approvals(status: str | None = None) -> list[dict]:
    return approvals.list_approvals(status)


class Decision(BaseModel):
    reviewer: str = "ops.lead"
    note: str = ""


@app.post("/api/approvals/{approval_id}/{action}")
def decide(approval_id: int, action: str, decision: Decision) -> dict:
    if action not in ("approve", "reject"):
        raise HTTPException(404, "unknown action")
    try:
        fn = approvals.approve if action == "approve" else approvals.reject
        return fn(approval_id, decision.reviewer, decision.note)
    except ToolError as exc:
        raise HTTPException(409, str(exc)) from exc


# --- missions and briefings ---------------------------------------------------------
@app.get("/api/missions")
def list_missions() -> list[dict]:
    return missions.list_missions()


@app.put("/api/missions/{name}")
def toggle_mission(name: str, body: Toggle) -> list[dict]:
    if name not in missions.MISSIONS:
        raise HTTPException(404, "unknown mission")
    missions.set_enabled(name, body.enabled)
    return missions.list_missions()


@app.post("/api/missions/{name}/run", status_code=202)
def run_mission(name: str) -> dict:
    if name not in missions.MISSIONS:
        raise HTTPException(404, "unknown mission")
    threading.Thread(target=missions.run, args=(name,), daemon=True).start()
    return {"started": name}


@app.get("/api/briefing")
def latest_briefing() -> dict | None:
    row = db.query_one("SELECT * FROM briefings ORDER BY id DESC LIMIT 1")
    return {**row, "content": json.loads(row["content"])} if row else None


# --- metrics, records, events -------------------------------------------------------
@app.get("/api/metrics")
def get_metrics() -> dict:
    return metrics.compute()


@app.get("/api/records/{table}")
def records(table: str) -> list[dict]:
    if table not in RECORD_TABLES:
        raise HTTPException(404, "unknown table")
    return db.query(RECORD_TABLES[table])


@app.get("/api/events")
def list_events(after: int = 0, limit: int = 100) -> list[dict]:
    return events.since(after, limit)


@app.get("/api/stream")
async def stream(request: Request, after: int = 0) -> StreamingResponse:
    """Server-sent events: the activity feed, pushed as it happens."""

    async def gen():
        last = after or (events.since(0, 1) or [{"id": 0}])[-1]["id"]
        yield "retry: 2000\n\n"
        while not await request.is_disconnected():
            for event in events.since(last, 50):
                last = event["id"]
                yield f"id: {event['id']}\nevent: activity\ndata: {json.dumps(event)}\n\n"
            yield ": keep-alive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/api/reset")
def reset() -> dict:
    db.init_db(reset=True)
    events.emit("system", "demo data restored", level="warning")
    return {"reset": True}
