"""Accounts-payable tools: vendors, purchase orders, invoice intake, 3-way match, payments.

The match itself is plain code, not the model: arithmetic and tolerances must be exact and
auditable. The model's job is extraction, judgment on exceptions, and communication.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from opspilot.core import db
from opspilot.core.tools import ToolContext, ToolError, tool


class FindVendor(BaseModel):
    query: str = Field(description="Vendor name or email as written on the invoice.")


@tool("find_vendor", "Look up a vendor in the ERP by name or email (partial match).")
def find_vendor(args: FindVendor, ctx: ToolContext) -> dict:
    like = f"%{args.query.strip().lower()}%"
    rows = db.query(
        "SELECT * FROM vendors WHERE lower(name) LIKE ? OR lower(email) LIKE ? "
        "OR ? LIKE '%' || lower(name) || '%'",
        (like, like, args.query.lower()),
    )
    if not rows:
        return {"found": False, "note": "Unknown vendor. Do not pay; put the invoice on hold."}
    return {"found": True, "vendors": rows}


class GetPurchaseOrder(BaseModel):
    po_id: str = Field(description="Purchase order id, e.g. 'PO-5001'.")


@tool("get_purchase_order", "Get a purchase order with its lines and goods-received quantities.")
def get_purchase_order(args: GetPurchaseOrder, ctx: ToolContext) -> dict:
    po = db.query_one("SELECT * FROM purchase_orders WHERE id = ?", (args.po_id.upper(),))
    if not po:
        raise ToolError(f"Purchase order {args.po_id} not found.")
    lines = db.query("SELECT sku, description, qty, unit_price FROM po_lines WHERE po_id = ?", (po["id"],))
    received = db.query("SELECT sku, qty_received, received_at FROM receipts WHERE po_id = ?", (po["id"],))
    return {"purchase_order": po, "lines": lines, "received": received}


class CheckDuplicate(BaseModel):
    vendor_id: str
    invoice_number: str
    total: float


@tool(
    "check_duplicate_invoice",
    "Check the ledger for an invoice already received with the same number, or the same total.",
)
def check_duplicate_invoice(args: CheckDuplicate, ctx: ToolContext) -> dict:
    matches = db.query(
        "SELECT id, invoice_number, po_id, total, status, created_at FROM invoices "
        "WHERE vendor_id = ? AND (lower(invoice_number) = lower(?) OR abs(total - ?) < 0.01)",
        (args.vendor_id, args.invoice_number, args.total),
    )
    return {"possible_duplicates": matches, "is_duplicate": bool(matches)}


class InvoiceLine(BaseModel):
    sku: str
    qty: int = Field(gt=0)
    unit_price: float = Field(ge=0)


class RecordInvoice(BaseModel):
    vendor_id: str
    invoice_number: str
    po_id: str | None = Field(None, description="PO referenced on the invoice, if any.")
    total: float = Field(description="Invoice total as printed.")
    currency: str = "USD"
    due_date: str | None = Field(None, description="YYYY-MM-DD if printed on the invoice.")
    other_charges: float = Field(0, description="Tax, shipping or fees outside the item lines.")
    lines: list[InvoiceLine]


def _record_precheck(args: RecordInvoice, ctx: ToolContext) -> None:
    if not db.query_one("SELECT id FROM vendors WHERE id = ?", (args.vendor_id,)):
        raise ToolError(f"Vendor {args.vendor_id} not found. Use find_vendor first.")
    lines_total = sum(line.qty * line.unit_price for line in args.lines) + args.other_charges
    if abs(lines_total - args.total) > 0.01:
        raise ToolError(
            f"Lines plus other charges add up to {lines_total:.2f} but the total is "
            f"{args.total:.2f}. Re-read the invoice; if it truly doesn't add up, record the "
            "lines as printed with other_charges set to the difference and flag it."
        )


@tool(
    "record_invoice",
    "Enter an extracted invoice into the ERP with status 'received'. Returns its id.",
    risk="write",
    precheck=_record_precheck,
)
def record_invoice(args: RecordInvoice, ctx: ToolContext) -> dict:
    _record_precheck(args, ctx)
    invoice_id = db.execute(
        "INSERT INTO invoices (vendor_id, invoice_number, po_id, total, currency, status, due_date) "
        "VALUES (?,?,?,?,?,?,?)",
        (args.vendor_id, args.invoice_number, args.po_id, args.total, args.currency, "received",
         args.due_date),
    )
    for line in args.lines:
        db.execute(
            "INSERT INTO invoice_lines VALUES (?,?,?,?)",
            (invoice_id, line.sku, line.qty, line.unit_price),
        )
    db.audit(ctx.actor, "invoice.recorded", {"invoice_id": invoice_id, "number": args.invoice_number})
    return {"invoice_id": invoice_id, "status": "received"}


class ThreeWayMatch(BaseModel):
    invoice_id: int


def match_invoice(invoice_id: int, tolerance: float) -> dict:
    """Compare invoice lines to the PO (price, quantity ordered) and to goods received."""
    invoice = db.query_one("SELECT * FROM invoices WHERE id = ?", (invoice_id,))
    if not invoice:
        raise ToolError(f"Invoice {invoice_id} not found.")
    if not invoice["po_id"]:
        return {"matched": False, "exceptions": ["No purchase order referenced."]}
    po_lines = {r["sku"]: r for r in db.query("SELECT * FROM po_lines WHERE po_id = ?", (invoice["po_id"],))}
    if not po_lines:
        return {"matched": False, "exceptions": [f"Purchase order {invoice['po_id']} not found."]}
    received: dict[str, int] = {}
    for r in db.query("SELECT sku, qty_received FROM receipts WHERE po_id = ?", (invoice["po_id"],)):
        received[r["sku"]] = received.get(r["sku"], 0) + r["qty_received"]
    vendor_po = db.query_one("SELECT vendor_id FROM purchase_orders WHERE id = ?", (invoice["po_id"],))

    exceptions, lines = [], []
    if vendor_po and vendor_po["vendor_id"] != invoice["vendor_id"]:
        exceptions.append("Invoice vendor differs from the purchase order's vendor.")
    for line in db.query("SELECT * FROM invoice_lines WHERE invoice_id = ?", (invoice_id,)):
        sku = line["sku"]
        po = po_lines.get(sku)
        row = {"sku": sku, "invoiced_qty": line["qty"], "invoiced_price": line["unit_price"]}
        if not po:
            exceptions.append(f"{sku}: not on purchase order {invoice['po_id']}.")
            lines.append({**row, "ok": False})
            continue
        variance = (line["unit_price"] - po["unit_price"]) / po["unit_price"] if po["unit_price"] else 0
        got = received.get(sku, 0)
        row.update(po_qty=po["qty"], po_price=po["unit_price"], received_qty=got,
                   price_variance_pct=round(variance * 100, 2))
        ok = True
        if variance > tolerance:
            exceptions.append(
                f"{sku}: billed {line['unit_price']:.2f} vs PO {po['unit_price']:.2f} "
                f"(+{variance * 100:.1f}%, tolerance {tolerance * 100:.0f}%)."
            )
            ok = False
        if line["qty"] > po["qty"]:
            exceptions.append(f"{sku}: billed {line['qty']} units but PO ordered {po['qty']}.")
            ok = False
        if line["qty"] > got:
            exceptions.append(f"{sku}: billed {line['qty']} units but only {got} received.")
            ok = False
        lines.append({**row, "ok": ok})
    return {"invoice_id": invoice_id, "po_id": invoice["po_id"], "matched": not exceptions,
            "exceptions": exceptions, "lines": lines}


@tool(
    "three_way_match",
    """Run the 3-way match (invoice vs purchase order vs goods received) on a recorded invoice.
    Deterministic: trust its exceptions over your own arithmetic.""",
)
def three_way_match(args: ThreeWayMatch, ctx: ToolContext) -> dict:
    return match_invoice(args.invoice_id, ctx.policy.limits.price_tolerance)


class SetInvoiceStatus(BaseModel):
    invoice_id: int
    status: Literal["approved_for_payment", "on_hold", "rejected"]
    note: str = Field(description="Reason, listing each exception if not approved.")


@tool("set_invoice_status", "Approve an invoice for payment, put it on hold, or reject it.", risk="write")
def set_invoice_status(args: SetInvoiceStatus, ctx: ToolContext) -> dict:
    invoice = db.query_one("SELECT * FROM invoices WHERE id = ?", (args.invoice_id,))
    if not invoice:
        raise ToolError(f"Invoice {args.invoice_id} not found.")
    if args.status == "approved_for_payment":
        result = match_invoice(args.invoice_id, ctx.policy.limits.price_tolerance)
        if not result["matched"]:
            raise ToolError("Invoice fails the 3-way match and can't be approved: "
                            + " ".join(result["exceptions"]))
    db.execute("UPDATE invoices SET status = ?, notes = ? WHERE id = ?",
               (args.status, args.note, args.invoice_id))
    db.audit(ctx.actor, "invoice.status", {"invoice_id": args.invoice_id, "status": args.status})
    return {"invoice_id": args.invoice_id, "status": args.status}


class SchedulePayment(BaseModel):
    invoice_id: int
    pay_date: str | None = Field(None, description="YYYY-MM-DD; defaults to the due date or vendor terms.")


def _payment_precheck(args: SchedulePayment, ctx: ToolContext) -> None:
    invoice = db.query_one("SELECT status FROM invoices WHERE id = ?", (args.invoice_id,))
    if not invoice:
        raise ToolError(f"Invoice {args.invoice_id} not found.")
    if invoice["status"] != "approved_for_payment":
        raise ToolError(f"Invoice status is '{invoice['status']}'; only approved invoices can be paid.")
    if db.query_one("SELECT id FROM payments WHERE invoice_id = ? AND status != 'cancelled'", (args.invoice_id,)):
        raise ToolError("A payment is already scheduled for this invoice.")


def _payment_approval(args: SchedulePayment, ctx: ToolContext) -> str | None:
    row = db.query_one(
        "SELECT i.total, v.name, v.bank_verified FROM invoices i JOIN vendors v ON v.id = i.vendor_id "
        "WHERE i.id = ?",
        (args.invoice_id,),
    )
    reasons = []
    if row and not row["bank_verified"]:
        reasons.append(f"{row['name']}'s bank details are not verified; confirm by phone before paying.")
    limit = ctx.policy.limits.payment_autonomous if ctx.autonomous else ctx.policy.limits.payment_assisted
    if row and row["total"] > limit:
        reasons.append(
            f"Payments above ${limit:,.0f} need finance sign-off ({ctx.autonomy} mode)." if limit
            else f"Every payment needs finance sign-off ({ctx.autonomy} mode)."
        )
    return " ".join(reasons) or None


@tool(
    "schedule_payment",
    "Schedule payment of an approved invoice. Payments need finance sign-off before they run.",
    risk="write",
    precheck=_payment_precheck,
    needs_approval=_payment_approval,
)
def schedule_payment(args: SchedulePayment, ctx: ToolContext) -> dict:
    _payment_precheck(args, ctx)
    invoice = db.query_one(
        "SELECT i.*, v.payment_terms_days FROM invoices i JOIN vendors v ON v.id = i.vendor_id WHERE i.id = ?",
        (args.invoice_id,),
    )
    pay_date = args.pay_date or invoice["due_date"] or str(
        date.today() + timedelta(days=invoice["payment_terms_days"])
    )
    payment_id = db.execute(
        "INSERT INTO payments (invoice_id, amount, scheduled_for, status) VALUES (?,?,?,?)",
        (args.invoice_id, invoice["total"], pay_date, "scheduled"),
    )
    db.execute("UPDATE invoices SET status = 'payment_scheduled' WHERE id = ?", (args.invoice_id,))
    db.audit(ctx.actor, "payment.scheduled", {"payment_id": payment_id, "invoice_id": args.invoice_id})
    return {"payment_id": payment_id, "scheduled_for": pay_date, "amount": invoice["total"]}
