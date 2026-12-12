"""Outcome ledger: what each case was worth, what it cost, and what to bill.

Agencies don't sell seats to agents; they sell outcomes. Every finished case is classified
(ticket resolved, invoice exception caught, lead qualified...), priced from the client's
price book, and set against its AI cost and the value it delivered: desk time saved, money
protected (overcharges, duplicates, fraud stopped) and pipeline created.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime

from opspilot.core import db, workspace

KIND_LABELS = {
    "ticket_resolved": "Ticket resolved end to end",
    "ticket_assisted": "Ticket handled with a person",
    "invoice_processed": "Invoice processed",
    "invoice_exception": "Invoice exception caught",
    "duplicate_blocked": "Duplicate invoice blocked",
    "lead_qualified": "Lead qualified and routed",
    "lead_nurtured": "Lead added to nurture",
    "lead_screened": "Enquiry screened out",
}


def classify(agent: str, outcome: dict, approvals: int, handoffs: int) -> str | None:
    if agent == "support":
        clean = outcome.get("resolution") == "resolved" and not approvals and not handoffs
        return "ticket_resolved" if clean else "ticket_assisted"
    if agent == "invoices":
        decision = outcome.get("decision")
        if decision == "duplicate":
            return "duplicate_blocked"
        return "invoice_processed" if decision == "approved_for_payment" else "invoice_exception"
    if agent == "leads":
        tier = outcome.get("tier")
        return {"A": "lead_qualified", "B": "lead_qualified", "C": "lead_nurtured"}.get(tier, "lead_screened")
    return None


def _money_protected(kind: str, outcome: dict) -> float:
    """Money that would have gone out wrongly without the catch."""
    if kind == "duplicate_blocked":
        return float(outcome.get("total") or 0)
    if kind != "invoice_exception":
        return 0.0
    if outcome.get("fraud_signals"):
        return float(outcome.get("total") or 0)
    invoice_id = outcome.get("invoice_id")
    if not invoice_id:
        return 0.0
    from opspilot.core import policy
    from opspilot.integrations.erp import match_invoice

    result = match_invoice(invoice_id, policy.active().limits.price_tolerance)
    protected = 0.0
    for line in result.get("lines", []):
        if "po_price" not in line:
            protected += line["invoiced_qty"] * line["invoiced_price"]
            continue
        over_price = max(0.0, line["invoiced_price"] - line["po_price"]) * line["invoiced_qty"]
        unreceived = max(0, line["invoiced_qty"] - line["received_qty"]) * line["invoiced_price"]
        protected += over_price + unreceived
    return round(protected, 2)


def record(run_id: int) -> dict | None:
    """Price one finished specialist run. Idempotent per run."""
    run = db.query_one("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not run or run["status"] != "completed" or not run["outcome"]:
        return None
    outcome = json.loads(run["outcome"])
    approvals = db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE run_id = ? AND mode = 'gate'",
                             (run_id,))["n"]
    handoffs = db.query_one("SELECT COUNT(*) AS n FROM steps WHERE run_id = ? AND name = 'create_task'",
                            (run_id,))["n"]
    kind = classify(run["agent"], outcome, approvals, handoffs)
    if not kind:
        return None
    p = workspace.profile()
    parent = db.query_one("SELECT cost_usd FROM runs WHERE id = ?", (run["parent_id"],)) if run["parent_id"] else None
    ai_cost = (run["cost_usd"] or 0) + ((parent or {}).get("cost_usd") or 0)
    pipeline = p.deal_value.get(outcome.get("tier", ""), 0.0) if run["agent"] == "leads" else 0.0
    row = {
        "run_id": run_id, "agent": run["agent"], "kind": kind,
        "billable_usd": p.price_book.get(kind, 0.0), "ai_cost_usd": round(ai_cost, 6),
        "minutes_saved": p.minutes_saved.get(kind, 0.0), "money_protected_usd": _money_protected(kind, outcome),
        "pipeline_usd": pipeline, "detail": outcome.get("summary", "")[:280],
    }
    db.execute(
        "INSERT OR REPLACE INTO outcomes (run_id, agent, kind, billable_usd, ai_cost_usd, minutes_saved, "
        "money_protected_usd, pipeline_usd, detail) VALUES (:run_id, :agent, :kind, :billable_usd, "
        ":ai_cost_usd, :minutes_saved, :money_protected_usd, :pipeline_usd, :detail)", row)
    return row


def month_bounds(month: str | None) -> tuple[str, str, str]:
    month = month or datetime.now(UTC).strftime("%Y-%m")
    year, mon = (int(x) for x in month.split("-"))
    nxt = f"{year + (mon == 12)}-{(mon % 12) + 1:02d}"
    return month, f"{month}-01", f"{nxt}-01"


def summary(month: str | None = None) -> dict:
    """The month's numbers for one client: billed, cost, margin, value and ROI."""
    month, start, end = month_bounds(month)
    p = workspace.profile()
    rows = db.query(
        "SELECT kind, COUNT(*) AS count, SUM(billable_usd) AS billed, SUM(ai_cost_usd) AS ai_cost, "
        "SUM(minutes_saved) AS minutes, SUM(money_protected_usd) AS protected, SUM(pipeline_usd) AS pipeline "
        "FROM outcomes WHERE created_at >= ? AND created_at < ? GROUP BY kind ORDER BY billed DESC",
        (start, end))
    billed = sum(r["billed"] or 0 for r in rows)
    ai_cost = sum(r["ai_cost"] or 0 for r in rows)
    hours = sum(r["minutes"] or 0 for r in rows) / 60
    protected = sum(r["protected"] or 0 for r in rows)
    pipeline = sum(r["pipeline"] or 0 for r in rows)
    value = hours * p.hourly_rate + protected
    return {
        "month": month, "client": p.name,
        "lines": [{**r, "label": KIND_LABELS.get(r["kind"], r["kind"]), "unit_price": p.price_book.get(r["kind"], 0)}
                  for r in rows],
        "outcomes": sum(r["count"] for r in rows),
        "billed_usd": round(billed, 2), "ai_cost_usd": round(ai_cost, 4),
        "margin_usd": round(billed - ai_cost, 2),
        "margin_pct": round((billed - ai_cost) / billed, 3) if billed else None,
        "hours_saved": round(hours, 1), "labor_value_usd": round(hours * p.hourly_rate, 2),
        "money_protected_usd": round(protected, 2), "pipeline_usd": round(pipeline, 2),
        "value_usd": round(value, 2), "roi": round(value / billed, 1) if billed else None,
    }


def recent(limit: int = 50) -> list[dict]:
    rows = db.query("SELECT * FROM outcomes ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["label"] = KIND_LABELS.get(r["kind"], r["kind"])
    return rows


def statement_markdown(month: str | None = None) -> str:
    s = summary(month)
    lines = [
        f"# {s['client']}: statement for {s['month']}", "",
        "| Outcome | Count | Unit price | Amount |", "|---|---:|---:|---:|",
    ]
    for line in s["lines"]:
        amount = line["billed"] or 0
        lines.append(f"| {line['label']} | {line['count']} | ${line['unit_price']:,.2f} | ${amount:,.2f} |")
    lines += [
        f"| **Total** | **{s['outcomes']}** | | **${s['billed_usd']:,.2f}** |", "",
        "## Value delivered", "",
        f"- {s['hours_saved']} hours of desk work, worth ${s['labor_value_usd']:,.2f}",
        f"- ${s['money_protected_usd']:,.2f} protected from overcharges, duplicates and fraud",
        f"- ${s['pipeline_usd']:,.2f} of qualified sales pipeline",
    ]
    if s["roi"]:
        lines.append(f"- Every $1 billed returned ${s['roi']} in value")
    return "\n".join(lines) + "\n"


def statement_csv(month: str | None = None) -> str:
    s = summary(month)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["client", "month", "outcome", "count", "unit_price_usd", "amount_usd"])
    for line in s["lines"]:
        amount = round(line["billed"] or 0, 2)
        w.writerow([s["client"], s["month"], line["label"], line["count"], line["unit_price"], amount])
    return out.getvalue()
