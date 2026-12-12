"""Proactive missions: work the system starts on its own, on a schedule.

Some missions are plain code (the payment run is arithmetic and policy, so no model is
needed). Others hand an agent a work order. Every mission is idempotent: it marks what it
handled so the next tick does not repeat it.
"""

from __future__ import annotations

import json
import random
import time
from collections.abc import Callable
from dataclasses import dataclass

from opspilot.core import db, events, policy, state
from opspilot.core.config import get_settings
from opspilot.core.llm import LLM, default_llm
from opspilot.core.tools import ToolContext, ToolError, get_tool


@dataclass(frozen=True)
class Mission:
    name: str
    title: str
    description: str
    interval_s: int
    enabled: bool
    fn: Callable[[Callable[[], LLM]], str]
    uses_model: bool = True


def sla_watchdog(llm: Callable[[], LLM]) -> str:
    """Tickets left waiting past the SLA get a status update or an escalation."""
    from opspilot.autonomy.orchestrator import run_task

    minutes = policy.active().limits.sla_minutes
    tickets = db.query(
        "SELECT * FROM tickets WHERE status IN ('open', 'pending_internal') AND sla_checked_at IS NULL "
        "AND (julianday('now') - julianday(created_at)) * 1440 > ? ORDER BY id LIMIT 3",
        (minutes,),
    )
    for t in tickets:
        db.execute("UPDATE tickets SET sla_checked_at = CURRENT_TIMESTAMP WHERE id = ?", (t["id"],))
        run_task("support", (
            f"SLA check: ticket #{t['id']} from {t['customer_email']} ('{t['subject']}') has waited over "
            f"{minutes:.0f} minutes with status '{t['status']}'. Look up the customer and order. If an "
            "approval or task is pending, reply with a short, honest status update. If nothing is "
            "pending, resolve it within policy or escalate to 'support-tier2'. Then update the ticket."
        ), channel="mission:sla_watchdog", llm=llm())
    return f"{len(tickets)} overdue ticket(s) handled" if tickets else "no overdue tickets"


def payment_run(llm: Callable[[], LLM]) -> str:
    """Schedule payment for every approved invoice, through the same policy gates as agents."""
    invoices = db.query(
        "SELECT i.id FROM invoices i WHERE i.status = 'approved_for_payment' AND NOT EXISTS "
        "(SELECT 1 FROM payments p WHERE p.invoice_id = i.id AND p.status != 'cancelled') "
        "AND NOT EXISTS (SELECT 1 FROM approvals a WHERE a.tool = 'schedule_payment' AND a.status = 'pending' "
        "AND json_extract(a.args, '$.invoice_id') = i.id)"
    )
    tool = get_tool("schedule_payment")
    ctx = ToolContext(None, "invoices", get_settings(), actor="mission:payment_run",
                      autonomy=state.autonomy("invoices"))
    from opspilot.core import approvals

    scheduled = held = 0
    for inv in invoices:
        args = tool.input_model(invoice_id=inv["id"])
        try:
            tool.precheck(args, ctx)
            reason = tool.needs_approval(args, ctx)
            if reason:
                approvals.request(None, "invoices", tool.name, args.model_dump(), reason)
                held += 1
            else:
                tool.fn(args, ctx)
                scheduled += 1
        except ToolError as exc:
            events.emit("mission", f"payment run skipped invoice {inv['id']}: {exc}", level="warning")
    return f"{scheduled} payment(s) scheduled, {held} sent for sign-off" if invoices else "nothing to pay"


def lead_followup(llm: Callable[[], LLM]) -> str:
    """Qualified leads with no follow-up after N hours get a nudge from the sales agent."""
    from opspilot.autonomy.orchestrator import run_task

    hours = policy.active().limits.lead_followup_hours
    leads = db.query(
        "SELECT * FROM leads WHERE status = 'qualified' AND followed_up_at IS NULL "
        "AND (julianday('now') - julianday(created_at)) * 24 > ? ORDER BY score DESC LIMIT 2",
        (hours,),
    )
    for lead in leads:
        db.execute("UPDATE leads SET followed_up_at = CURRENT_TIMESTAMP WHERE id = ?", (lead["id"],))
        run_task("leads", (
            f"Follow-up: lead #{lead['id']} {lead['name']} <{lead['email']}> at {lead['company_domain']} "
            f"(tier {lead['tier']}, owner {lead['owner']}) has had no follow-up for {hours:.0f}+ hours. "
            f"Their request: {lead['message']}. Update the existing lead (existing_lead_id={lead['id']}), "
            "send a short, specific follow-up email, and create a task for the owner."
        ), channel="mission:lead_followup", llm=llm())
    return f"{len(leads)} lead(s) followed up" if leads else "no stale leads"


def ops_briefing(llm: Callable[[], LLM]) -> str:
    from opspilot.autonomy.orchestrator import run_task

    result = run_task("analyst", "Write the operations briefing for right now.", channel="mission:ops_briefing",
                      llm=llm())
    if result.status != "completed":
        return f"briefing failed: {result.error}"
    o = result.outcome
    content = json.dumps({k: o[k] for k in ("highlights", "risks", "recommendations", "summary")})
    db.execute("INSERT INTO briefings (run_id, headline, content) VALUES (?,?,?)",
               (result.run_id, o["headline"], content))
    return o["headline"]


def traffic_simulator(llm: Callable[[], LLM]) -> str:
    """Demo only: drop a realistic message into the inbox, as if a customer had just written."""
    from opspilot.autonomy.orchestrator import submit
    from opspilot.evals import load_cases

    case = random.choice(load_cases())
    submit(case["sender"], case["subject"], case["body"], source="simulator")
    return f"simulated: {case['title']}"


MISSIONS: dict[str, Mission] = {m.name: m for m in (
    Mission("sla_watchdog", "SLA watchdog", "Finds tickets waiting past the SLA and updates or escalates them.",
            300, True, sla_watchdog),
    Mission("payment_run", "Payment run", "Schedules approved invoices for payment through policy gates.",
            600, True, payment_run, uses_model=False),
    Mission("lead_followup", "Lead follow-up", "Nudges qualified leads nobody has followed up with.",
            900, True, lead_followup),
    Mission("ops_briefing", "Ops briefing", "Analyst agent writes a briefing for leadership.",
            3600, True, ops_briefing),
    Mission("traffic_simulator", "Traffic simulator", "Demo: injects a realistic inbound email. Uses tokens.",
            120, False, traffic_simulator, uses_model=False),
)}


def _row(name: str) -> dict:
    m = MISSIONS[name]
    row = db.query_one("SELECT * FROM missions WHERE name = ?", (name,))
    if not row:
        # Missions that spend tokens wait one interval after first boot instead of firing at once.
        first = time.time() if m.uses_model else 0
        db.execute("INSERT INTO missions (name, enabled, interval_s, last_run_at) VALUES (?,?,?,?)",
                   (name, int(m.enabled), m.interval_s, first))
        row = db.query_one("SELECT * FROM missions WHERE name = ?", (name,))
    return row


def list_missions() -> list[dict]:
    out = []
    for name, m in MISSIONS.items():
        row = _row(name)
        out.append({**row, "title": m.title, "description": m.description, "uses_model": m.uses_model,
                    "next_run_in_s": max(0, int(row["last_run_at"] + row["interval_s"] - time.time()))
                    if row["enabled"] else None})
    return out


def set_enabled(name: str, enabled: bool) -> None:
    _row(name)
    db.execute("UPDATE missions SET enabled = ? WHERE name = ?", (int(enabled), name))
    events.emit("mission", f"{MISSIONS[name].title} {'enabled' if enabled else 'disabled'}")


def run(name: str, llm_factory: Callable[[], LLM] = default_llm) -> str:
    mission = MISSIONS[name]
    _row(name)
    db.execute("UPDATE missions SET last_run_at = ? WHERE name = ?", (time.time(), name))
    events.emit("mission", f"{mission.title} started")
    try:
        result, status, level = mission.fn(llm_factory), "ok", "success"
    except Exception as exc:  # noqa: BLE001 - a broken mission must not stop the autopilot
        result, status, level = f"error: {exc}", "error", "error"
    db.execute("UPDATE missions SET last_status = ?, last_result = ?, runs = runs + 1 WHERE name = ?",
               (status, result, name))
    events.emit("mission", f"{mission.title}: {result}", level=level)
    return result


def due() -> list[str]:
    from opspilot.demo import live

    now = time.time()
    return [r["name"] for r in list_missions() if r["enabled"] and now - r["last_run_at"] >= r["interval_s"]
            and not (live.enabled() and r["uses_model"])]  # the public demo has no model to spend
