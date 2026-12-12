"""HTTP API and the operations dashboard."""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import approvals, db, orchestrator, tracing
from .config import get_settings
from .evals import load_cases
from .tools import ToolError

STATIC = Path(__file__).parent / "static"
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
# At most two inbound messages are worked at once, to stay inside API rate limits.
_workers = threading.BoundedSemaphore(2)



@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="OpsPilot", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health() -> dict:
    s = get_settings()
    return {"ok": True, "model": s.model, "effort": s.effort, "auto_refund_limit": s.auto_refund_limit}


@app.get("/api/scenarios")
def scenarios() -> list[dict]:
    return [{k: c[k] for k in ("id", "title", "sender", "subject", "body")} for c in load_cases()]


class Inbound(BaseModel):
    sender: str
    subject: str
    body: str


def _work(inbound_id: int) -> None:
    with _workers:
        try:
            orchestrator.process(inbound_id)
        except Exception as exc:  # noqa: BLE001 - surface any crash on the inbox row
            db.execute("UPDATE inbound SET status = 'failed', error = ? WHERE id = ?", (str(exc), inbound_id))


@app.post("/api/inbound", status_code=202)
def post_inbound(msg: Inbound) -> dict:
    inbound_id = orchestrator.submit(msg.sender, msg.subject, msg.body)
    threading.Thread(target=_work, args=(inbound_id,), daemon=True).start()
    return {"inbound_id": inbound_id, "status": "queued"}


@app.get("/api/inbound")
def list_inbound() -> list[dict]:
    return db.query("SELECT * FROM inbound ORDER BY id DESC LIMIT 100")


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


@app.get("/api/records/{table}")
def records(table: str) -> list[dict]:
    if table not in RECORD_TABLES:
        raise HTTPException(404, "unknown table")
    return db.query(RECORD_TABLES[table])


@app.get("/api/metrics")
def metrics() -> dict:
    settings = get_settings()
    specialist = db.query(
        "SELECT r.id, r.agent, r.status, r.duration_ms, "
        "(SELECT COUNT(*) FROM approvals a WHERE a.run_id = r.id) AS approvals, "
        "(SELECT COUNT(*) FROM steps s WHERE s.run_id = r.id AND s.name = 'create_task') AS handoffs "
        "FROM runs r WHERE r.agent != 'router'"
    )
    completed = [r for r in specialist if r["status"] == "completed"]
    touchless = [r for r in completed if not r["approvals"] and not r["handoffs"]]
    # Touchless work saves the full manual time; assisted work (a person still approves or
    # takes a hand-off) is counted at half.
    minutes = sum(
        settings.manual_minutes.get(r["agent"], 0) * (1 if r in touchless else 0.5) for r in completed
    )
    totals = db.query_one(
        "SELECT COUNT(*) AS runs, COALESCE(SUM(cost_usd), 0) AS cost, "
        "COALESCE(SUM(input_tokens), 0) AS tin, COALESCE(SUM(output_tokens), 0) AS tout FROM runs"
    )
    inbound = db.query("SELECT route, status, COUNT(*) AS n FROM inbound GROUP BY route, status")
    n_inbound = sum(r["n"] for r in inbound)
    durations = sorted(r["duration_ms"] or 0 for r in completed)
    return {
        "inbound": n_inbound,
        "by_route": _group(inbound, "route"),
        "by_status": _group(inbound, "status"),
        "specialist_runs": len(specialist),
        "completed": len(completed),
        "failed": sum(r["status"] == "failed" for r in specialist),
        "touchless_rate": round(len(touchless) / len(completed), 3) if completed else 0,
        "pending_approvals": db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE status = 'pending'")["n"],
        "hours_saved": round(minutes / 60, 2),
        "cost_usd": round(totals["cost"], 4),
        "cost_per_message": round(totals["cost"] / n_inbound, 4) if n_inbound else 0,
        "tokens": {"input": totals["tin"], "output": totals["tout"]},
        "median_ms": durations[len(durations) // 2] if durations else 0,
    }


def _group(rows: list[dict], key: str) -> dict:
    out: dict[str, int] = {}
    for row in rows:
        out[row[key] or "pending"] = out.get(row[key] or "pending", 0) + row["n"]
    return out


@app.post("/api/reset")
def reset() -> dict:
    db.init_db(reset=True)
    return {"reset": True}
