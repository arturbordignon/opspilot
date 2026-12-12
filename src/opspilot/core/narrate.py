"""Turn raw trace steps into what a person would say the agent did.

Traces are for engineers; people supervising agents want a sentence per step: "Found Sofia
Ramirez with 1 order", "Refund of $149.00 on O-1003 is waiting for you". Each narrated step
carries a state the UI can show: done, held (waiting for a person), recorded (shadow mode),
thought (the agent's own reasoning), error.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from opspilot.core import db

Step = dict[str, Any]
TEAM_NAMES = {"support": "Support", "invoices": "Accounts payable", "leads": "Sales"}


def _money(value: Any) -> str:
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return str(value)


def _load(text: str | None) -> Any:
    if not text:
        return {}
    try:
        return json.loads(text)
    except ValueError:
        return text


# One function per tool: (args, output) -> sentence, phrased as already done.
DONE: dict[str, Callable[[dict, Any], str]] = {
    "lookup_customer": lambda a, o: (
        f"Found {o['customer']['name']} with {len(o.get('orders', []))} order"
        f"{'' if len(o.get('orders', [])) == 1 else 's'}" if isinstance(o, dict) and o.get("found")
        else f"No customer found for {a.get('email')}"),
    "get_order": lambda a, o: (f"Checked order {a.get('order_id')}: {o['order']['status']}"
                               if isinstance(o, dict) and o.get("order") else f"Checked order {a.get('order_id')}"),
    "search_kb": lambda a, o: (
        "Read help articles " + ", ".join(r["id"] for r in o.get("results", [])[:3])
        if isinstance(o, dict) and o.get("results") else f"Searched the help articles for “{a.get('query')}”"),
    "issue_refund": lambda a, o: f"Refunded {_money(a.get('amount'))} on {a.get('order_id')}",
    "cancel_order": lambda a, o: f"Cancelled order {a.get('order_id')}",
    "update_ticket": lambda a, o: f"Marked ticket #{a.get('ticket_id')} {str(a.get('status', '')).replace('_', ' ')}, "
                                  f"{a.get('priority')} priority",
    "reply_to_customer": lambda a, o: "Replied to the customer",
    "create_task": lambda a, o: f"Handed off to {a.get('assignee')}: {a.get('title')}",
    "find_vendor": lambda a, o: (f"Identified the vendor: {o['vendors'][0]['name']}"
                                 if isinstance(o, dict) and o.get("found") else "Vendor not recognised"),
    "get_purchase_order": lambda a, o: f"Pulled purchase order {a.get('po_id')}",
    "check_duplicate_invoice": lambda a, o: (
        "Found this invoice already in the ledger" if isinstance(o, dict) and o.get("is_duplicate")
        else "Checked for duplicates: none"),
    "record_invoice": lambda a, o: f"Recorded invoice {a.get('invoice_number')} for {_money(a.get('total'))}",
    "three_way_match": lambda a, o: (
        "3-way match is clean" if isinstance(o, dict) and o.get("matched")
        else f"3-way match found {len(o.get('exceptions', []))} problem"
             f"{'' if len(o.get('exceptions', [])) == 1 else 's'}" if isinstance(o, dict) else "Ran the 3-way match"),
    "set_invoice_status": lambda a, o: f"Set the invoice to {str(a.get('status', '')).replace('_', ' ')}",
    "schedule_payment": lambda a, o: (f"Scheduled payment for {o.get('scheduled_for')}"
                                      if isinstance(o, dict) else "Scheduled the payment"),
    "send_email": lambda a, o: f"Emailed {a.get('to')}",
    "find_lead": lambda a, o: (
        f"Checked the CRM: {o.get('count', 0)} existing lead{'' if o.get('count', 0) == 1 else 's'}"
        if isinstance(o, dict) else "Checked the CRM"),
    "enrich_company": lambda a, o: (
        f"Researched {o['company']['name']}: {o['company']['industry']}, {o['company']['employees']} people"
        if isinstance(o, dict) and o.get("company") else f"Researched {a.get('domain')}"),
    "upsert_lead": lambda a, o: f"Scored the lead {a.get('score')}/100, tier {a.get('tier')}",
    "get_ops_snapshot": lambda a, o: "Read this month's numbers",
    "list_open_work": lambda a, o: "Reviewed everything waiting on people",
}

HELD: dict[str, Callable[[dict], str]] = {
    "issue_refund": lambda a: f"Refund of {_money(a.get('amount'))} on {a.get('order_id')} is waiting for you",
    "schedule_payment": lambda a: f"Payment of invoice #{a.get('invoice_id')} is waiting for sign-off",
    "send_email": lambda a: f"Email to {a.get('to')} is waiting for your review",
}


def _would(tool: str, args: dict) -> str:
    sentence = DONE.get(tool, lambda a, o: tool.replace("_", " "))(args, {})
    return f"Would have: {sentence[0].lower()}{sentence[1:]}"


def narrate_step(step: dict) -> Step | None:
    kind, name = step["kind"], step["name"]
    args, output = _load(step["input"]), _load(step["output"])
    args = args if isinstance(args, dict) else {}
    if kind == "llm":
        text = (output or {}).get("text", "") if isinstance(output, dict) else ""
        return {"state": "thought", "text": text.strip()} if text.strip() else None
    if kind == "tool":
        if step["is_error"]:
            error = output.get("error") if isinstance(output, dict) else output
            return {"state": "error", "text": f"{name.replace('_', ' ').capitalize()} failed: {error}"}
        return {"state": "done", "text": DONE.get(name, lambda a, o: name.replace("_", " "))(args, output)}
    if kind == "approval":
        return {"state": "held", "text": HELD.get(name, lambda a: f"{name.replace('_', ' ')} is waiting for you")(args)}
    if kind == "simulated":
        return {"state": "recorded", "text": _would(name, args)}
    if kind == "outcome":
        return None
    if kind == "error":
        return {"state": "error", "text": f"Stopped: {output}"}
    return None


def narrate_run(run_id: int) -> list[Step]:
    rows = db.query("SELECT * FROM steps WHERE run_id = ? ORDER BY idx", (run_id,))
    return [s for s in (narrate_step(r) for r in rows) if s]


def explain_error(error: str | None) -> str | None:
    """Turn the errors people actually hit into a next step."""
    if not error:
        return None
    if "authentication" in error.lower() or "api_key" in error.lower():
        return ("Claude isn't connected, so no agent could read this. "
                "Run `ant auth login` or set ANTHROPIC_API_KEY, then retry.")
    if "budget" in error.lower():
        return f"Paused by the daily AI budget: {error}"
    return error.strip('"')


def cases(limit: int = 20) -> list[dict]:
    """Recent inbound messages as cases: who has it, what it did, what's waiting."""
    rows = db.query(
        "SELECT i.*, (SELECT COUNT(*) FROM approvals a WHERE a.run_id = i.run_id AND a.status = 'pending') AS pending "
        "FROM inbound i ORDER BY i.id DESC LIMIT ?", (limit,))
    out = []
    for row in rows:
        router = db.query_one("SELECT outcome FROM runs WHERE id = ?", (row["router_run_id"],)) \
            if row["router_run_id"] else None
        routed = _load(router["outcome"]) if router and router["outcome"] else {}
        run_id = row["run_id"]
        if not run_id and row["router_run_id"]:
            # still in progress: the specialist's run is the router run's child
            child = db.query_one("SELECT id FROM runs WHERE parent_id = ? ORDER BY id DESC LIMIT 1",
                                 (row["router_run_id"],))
            run_id = child["id"] if child else None
        run = db.query_one("SELECT agent, outcome, status, duration_ms FROM runs WHERE id = ?", (run_id,)) \
            if run_id else None
        outcome = _load(run["outcome"]) if run and run["outcome"] else {}
        steps: list[Step] = []
        if routed:
            target, reason = routed.get("route"), routed.get("reason", "")
            text = (f"Closed as out of scope: {reason}" if target == "other"
                    else f"Routed to {TEAM_NAMES.get(target, target)}: {reason}")
            steps.append({"state": "done", "text": text, "agent": "router"})
        if run_id:
            steps.extend(narrate_run(run_id))
        out.append({
            "id": row["id"], "subject": row["subject"], "sender": row["sender"], "source": row["source"],
            "status": row["status"], "route": row["route"], "agent": run["agent"] if run else None,
            "run_id": run_id, "router_run_id": row["router_run_id"], "pending": row["pending"],
            "created_at": row["created_at"], "error": explain_error(row["error"]), "steps": steps,
            "summary": outcome.get("summary") or outcome.get("headline"),
        })
    return out


def agent_status(agent: str) -> dict:
    """One line for the team panel: what this agent is doing right now."""
    working = db.query_one(
        "SELECT r.id, i.subject FROM runs r LEFT JOIN inbound i ON i.run_id = r.id "
        "WHERE r.agent = ? AND r.status = 'running' ORDER BY r.id DESC LIMIT 1", (agent,))
    if working:
        last = db.query_one("SELECT * FROM steps WHERE run_id = ? AND kind != 'llm' ORDER BY idx DESC LIMIT 1",
                            (working["id"],))
        doing = narrate_step(last)["text"] if last and narrate_step(last) else "Reading the case"
        return {"state": "working", "text": doing, "run_id": working["id"]}
    waiting = db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE agent = ? AND status = 'pending'", (agent,))["n"]
    if waiting:
        return {"state": "waiting", "text": f"Waiting for you on {waiting} decision{'s' if waiting != 1 else ''}"}
    last = db.query_one("SELECT ended_at FROM runs WHERE agent = ? AND status = 'completed' ORDER BY id DESC LIMIT 1",
                        (agent,))
    return {"state": "idle", "text": "Ready", "last_at": last["ended_at"] if last else None}
