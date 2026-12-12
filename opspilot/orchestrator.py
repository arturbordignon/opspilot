"""Inbox pipeline: route each inbound message, open the system record, run the specialist.

Deterministic steps (creating the ticket, choosing which agent runs) are code. The model is
used only where judgment is needed.
"""

from __future__ import annotations

import html

from . import db
from .agents import AGENTS
from .llm import LLM, default_llm
from .runtime import run_agent


def submit(sender: str, subject: str, body: str) -> int:
    return db.execute(
        "INSERT INTO inbound (sender, subject, body, status) VALUES (?,?,?,?)",
        (sender, subject, body, "queued"),
    )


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


def process(inbound_id: int, llm: LLM | None = None) -> dict:
    msg = db.query_one("SELECT * FROM inbound WHERE id = ?", (inbound_id,))
    if not msg:
        raise ValueError(f"inbound {inbound_id} not found")
    llm = llm or default_llm()
    message = render(msg["sender"], msg["subject"], msg["body"])

    _update(inbound_id, status="routing")
    routed = run_agent(AGENTS["router"], message, llm, channel="inbox")
    if routed.status != "completed":
        _update(inbound_id, status="failed", router_run_id=routed.run_id, error=routed.error)
        return {"inbound_id": inbound_id, "status": "failed", "router_run_id": routed.run_id}

    route = routed.outcome["route"]
    _update(inbound_id, route=route, router_run_id=routed.run_id)
    if route == "other":
        _update(inbound_id, status="closed")
        return {"inbound_id": inbound_id, "status": "closed", "route": route,
                "router_run_id": routed.run_id}

    header = ""
    if route == "support":
        ticket_id = db.execute(
            "INSERT INTO tickets (customer_email, subject, body) VALUES (?,?,?)",
            (msg["sender"], msg["subject"], msg["body"]),
        )
        header = f"Ticket #{ticket_id} was opened for this message.\n\n"

    _update(inbound_id, status="working")
    result = run_agent(AGENTS[route], header + message, llm, parent_id=routed.run_id, channel=route)
    _update(inbound_id, status=result.status, run_id=result.run_id, error=result.error)
    return {
        "inbound_id": inbound_id, "status": result.status, "route": route,
        "router_run_id": routed.run_id, "run_id": result.run_id, "outcome": result.outcome,
    }
