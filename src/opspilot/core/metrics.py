"""Operating metrics, shared by the dashboard API and the analyst agent."""

from __future__ import annotations

from opspilot.core import db
from opspilot.core.config import get_settings


def compute() -> dict:
    settings = get_settings()
    specialist = db.query(
        "SELECT r.id, r.agent, r.status, r.duration_ms, "
        "(SELECT COUNT(*) FROM approvals a WHERE a.run_id = r.id) AS approvals, "
        "(SELECT COUNT(*) FROM steps s WHERE s.run_id = r.id AND s.name = 'create_task') AS handoffs "
        "FROM runs r WHERE r.agent IN ('support', 'invoices', 'leads')"
    )
    completed = [r for r in specialist if r["status"] == "completed"]
    touchless = {r["id"] for r in completed if not r["approvals"] and not r["handoffs"]}
    # Touchless work saves the full manual time; assisted work (a person still approves or
    # takes a hand-off) is counted at half.
    minutes = sum(
        settings.manual_minutes.get(r["agent"], 0) * (1 if r["id"] in touchless else 0.5) for r in completed
    )
    totals = db.query_one(
        "SELECT COUNT(*) AS runs, COALESCE(SUM(cost_usd), 0) AS cost, "
        "COALESCE(SUM(input_tokens), 0) AS tin, COALESCE(SUM(output_tokens), 0) AS tout FROM runs"
    )
    inbound = db.query("SELECT route, status, COUNT(*) AS n FROM inbound GROUP BY route, status")
    n_inbound = sum(r["n"] for r in inbound)
    durations = sorted(r["duration_ms"] or 0 for r in completed)
    per_agent: dict[str, dict] = {}
    for r in specialist:
        a = per_agent.setdefault(r["agent"], {"runs": 0, "completed": 0, "touchless": 0})
        a["runs"] += 1
        a["completed"] += r["status"] == "completed"
        a["touchless"] += r["id"] in touchless
    return {
        "inbound": n_inbound,
        "by_route": _group(inbound, "route"),
        "by_status": _group(inbound, "status"),
        "specialist_runs": len(specialist),
        "completed": len(completed),
        "failed": sum(r["status"] == "failed" for r in specialist),
        "touchless_rate": round(len(touchless) / len(completed), 3) if completed else 0,
        "pending_approvals": db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE status = 'pending'")["n"],
        "open_tasks": db.query_one("SELECT COUNT(*) AS n FROM tasks WHERE status = 'open'")["n"],
        "hours_saved": round(minutes / 60, 2),
        "cost_usd": round(totals["cost"], 4),
        "cost_per_message": round(totals["cost"] / n_inbound, 4) if n_inbound else 0,
        "tokens": {"input": totals["tin"], "output": totals["tout"]},
        "median_ms": durations[len(durations) // 2] if durations else 0,
        "per_agent": per_agent,
    }


def _group(rows: list[dict], key: str) -> dict:
    out: dict[str, int] = {}
    for row in rows:
        out[row[key] or "pending"] = out.get(row[key] or "pending", 0) + row["n"]
    return out
