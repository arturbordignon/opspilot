"""Inbox pipeline: route each inbound message, open the system record, run the specialist.

Deterministic steps (creating the ticket, choosing which agent runs, retrying) are code. The
model is used only where judgment is needed.
"""

from __future__ import annotations

import html
import time

from opspilot.agents import AGENTS
from opspilot.core import db, events, ledger
from opspilot.core.config import get_settings
from opspilot.core.llm import LLM, default_llm
from opspilot.core.runtime import RunResult, run_agent


def submit(sender: str, subject: str, body: str, source: str = "api", status: str = "queued") -> int:
    """Queue a message for the autopilot; status 'claimed' keeps it for the caller to process."""
    inbound_id = db.execute(
        "INSERT INTO inbound (sender, subject, body, status, source) VALUES (?,?,?,?,?)",
        (sender, subject, body, status, source),
    )
    events.emit("inbound", f"new message from {sender}: {subject or '(no subject)'}",
                ref=f"inbound:{inbound_id}")
    return inbound_id


def render(sender: str, subject: str, body: str) -> str:
    """Wrap untrusted text in tags it cannot close early."""
    safe = body.replace("</inbound_message>", "&lt;/inbound_message&gt;")
    return (
        f'<inbound_message from="{html.escape(sender)}" subject="{html.escape(subject)}">\n'
        f"{safe}\n</inbound_message>"
    )


def _update(inbound_id: int, **fields) -> None:
    sets = ", ".join(f"{k} = :{k}" for k in fields)
    db.execute(f"UPDATE inbound SET {sets} WHERE id = :id", {**fields, "id": inbound_id})


def _fail(inbound_id: int, attempts: int, error: str | None, **fields) -> str:
    """Schedule a retry with backoff, or give up after max attempts."""
    if attempts < get_settings().max_attempts:
        _update(inbound_id, status="retry", error=error, next_attempt_at=time.time() + 20 * attempts, **fields)
        events.emit("retry", f"message #{inbound_id} failed (attempt {attempts}); retrying",
                    ref=f"inbound:{inbound_id}", level="warning")
        return "retry"
    _update(inbound_id, status="failed", error=error, **fields)
    events.emit("inbound", f"message #{inbound_id} failed after {attempts} attempts: {error}",
                ref=f"inbound:{inbound_id}", level="error")
    return "failed"


def process(inbound_id: int, llm: LLM | None = None) -> dict:
    msg = db.query_one("SELECT * FROM inbound WHERE id = ?", (inbound_id,))
    if not msg:
        raise ValueError(f"inbound {inbound_id} not found")
    llm = llm or default_llm()
    attempts = (msg["attempts"] or 0) + 1
    message = render(msg["sender"], msg["subject"], msg["body"])

    _update(inbound_id, status="routing", attempts=attempts)
    routed = run_agent(AGENTS["router"], message, llm, channel="inbox")
    if routed.status != "completed":
        status = _fail(inbound_id, attempts, routed.error, router_run_id=routed.run_id)
        return {"inbound_id": inbound_id, "status": status, "router_run_id": routed.run_id}

    route = routed.outcome["route"]
    _update(inbound_id, route=route, router_run_id=routed.run_id)
    if route == "other":
        _update(inbound_id, status="closed")
        events.emit("routed", f"#{inbound_id} is out of scope ({routed.outcome['reason']})",
                    agent="router", ref=f"inbound:{inbound_id}")
        return {"inbound_id": inbound_id, "status": "closed", "route": route,
                "router_run_id": routed.run_id, "outcome": routed.outcome}
    events.emit("routed", f"#{inbound_id} → {route}", agent="router", ref=f"inbound:{inbound_id}")

    header = ""
    if route == "support":
        ticket = db.query_one("SELECT id FROM tickets WHERE body = ? AND customer_email = ?",
                              (msg["body"], msg["sender"]))  # reuse the ticket on a retry
        ticket_id = ticket["id"] if ticket else db.execute(
            "INSERT INTO tickets (customer_email, subject, body) VALUES (?,?,?)",
            (msg["sender"], msg["subject"], msg["body"]),
        )
        header = f"Ticket #{ticket_id} was opened for this message.\n\n"

    _update(inbound_id, status="working")
    result = run_agent(AGENTS[route], header + message, llm, parent_id=routed.run_id, channel=route)
    if result.status == "completed":
        _update(inbound_id, status="completed", run_id=result.run_id, error=None)
        ledger.record(result.run_id)
        summary = (result.outcome or {}).get("summary", "done")
        events.emit("completed", summary, agent=route, ref=f"run:{result.run_id}", level="success")
        status = "completed"
    else:
        status = _fail(inbound_id, attempts, result.error, run_id=result.run_id)
    return {
        "inbound_id": inbound_id, "status": status, "route": route,
        "router_run_id": routed.run_id, "run_id": result.run_id, "outcome": result.outcome,
    }


def run_task(agent: str, instruction: str, *, channel: str, llm: LLM | None = None) -> RunResult:
    """Run an agent on an internal task (from a scheduled mission), not an inbound message."""
    content = f'<internal_task source="{html.escape(channel)}">\n{instruction}\n</internal_task>'
    result = run_agent(AGENTS[agent], content, llm or default_llm(), channel=channel)
    if result.status == "completed":
        summary = (result.outcome or {}).get("summary") or (result.outcome or {}).get("headline", "done")
        events.emit("completed", summary, agent=agent, ref=f"run:{result.run_id}", level="success")
    return result
