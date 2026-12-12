import pytest

from opspilot.core import db
from opspilot.core.tools import REGISTRY, ToolError
from opspilot.integrations import crm, erp, helpdesk


def test_every_tool_has_a_valid_schema():
    for tool in REGISTRY.values():
        schema = tool.schema()
        assert schema["input_schema"]["type"] == "object"
        assert schema["description"]


# --- support -------------------------------------------------------------------------
def test_refund_cannot_exceed_order_amount(ctx):
    args = helpdesk.IssueRefund(order_id="O-1001", amount=500, reason="x")
    with pytest.raises(ToolError, match="exceeds"):
        helpdesk._refund_precheck(args, ctx)


def test_refunds_accumulate_against_order_amount(ctx):
    helpdesk.issue_refund.fn(helpdesk.IssueRefund(order_id="O-1001", amount=100, reason="x"), ctx)
    with pytest.raises(ToolError):
        helpdesk._refund_precheck(helpdesk.IssueRefund(order_id="O-1001", amount=30, reason="x"), ctx)


def test_refund_approval_depends_on_autonomy(ctx):
    args = helpdesk.IssueRefund(order_id="O-1003", amount=149, reason="x")
    assert "assisted limit" in helpdesk._refund_approval(args, ctx)
    ctx.autonomy = "autonomous"
    assert helpdesk._refund_approval(args, ctx) is None
    big = helpdesk.IssueRefund(order_id="O-1005", amount=900, reason="x")
    assert "autonomous limit" in helpdesk._refund_approval(big, ctx)


def test_cancel_only_while_processing(ctx):
    with pytest.raises(ToolError, match="shipped"):
        helpdesk.cancel_order.fn(helpdesk.CancelOrder(order_id="O-1002"), ctx)
    assert helpdesk.cancel_order.fn(helpdesk.CancelOrder(order_id="O-1006"), ctx)["status"] == "cancelled"


def test_lookup_customer_returns_orders(ctx):
    result = helpdesk.lookup_customer.fn(helpdesk.LookupCustomer(email="MAYA.CHEN@example.com"), ctx)
    assert result["found"] and {o["id"] for o in result["orders"]} == {"O-1001", "O-1006"}


# --- accounts payable ------------------------------------------------------------------
def _record(ctx, po, lines, number="T-1", vendor="V01"):
    total = sum(q * p for _, q, p in lines)
    args = erp.RecordInvoice(vendor_id=vendor, invoice_number=number, po_id=po, total=total,
                             lines=[erp.InvoiceLine(sku=s, qty=q, unit_price=p) for s, q, p in lines])
    return erp.record_invoice.fn(args, ctx)["invoice_id"]


def test_clean_invoice_matches(ctx):
    invoice_id = _record(ctx, "PO-5001", [("OAK-ST-01", 40, 52.0), ("OAK-DT-02", 10, 610.0)])
    assert erp.match_invoice(invoice_id, 0.02)["matched"]


def test_price_variance_is_an_exception(ctx):
    invoice_id = _record(ctx, "PO-5003", [("CER-DIN-16", 60, 58.0)], vendor="V03")
    result = erp.match_invoice(invoice_id, 0.02)
    assert not result["matched"] and "+7.4%" in result["exceptions"][0]


def test_billing_more_than_received_is_an_exception(ctx):
    invoice_id = _record(ctx, "PO-5002", [("LIN-DUV-Q", 100, 31.5), ("LIN-PIL-2", 200, 8.0)], vendor="V02")
    exceptions = erp.match_invoice(invoice_id, 0.02)["exceptions"]
    assert any("only 150 received" in e for e in exceptions)


def test_record_rejects_totals_that_do_not_add_up(ctx):
    args = erp.RecordInvoice(vendor_id="V01", invoice_number="X", po_id="PO-5001", total=999,
                             lines=[erp.InvoiceLine(sku="OAK-ST-01", qty=1, unit_price=52)])
    with pytest.raises(ToolError, match="add up"):
        erp._record_precheck(args, ctx)


def test_cannot_approve_an_invoice_that_fails_the_match(ctx):
    invoice_id = _record(ctx, "PO-5003", [("CER-DIN-16", 60, 58.0)], vendor="V03")
    with pytest.raises(ToolError, match="fails the 3-way match"):
        erp.set_invoice_status.fn(erp.SetInvoiceStatus(invoice_id=invoice_id, status="approved_for_payment",
                                                       note="x"), ctx)


def test_duplicate_detected_by_number(ctx):
    result = erp.check_duplicate_invoice.fn(
        erp.CheckDuplicate(vendor_id="V01", invoice_number="ow-2291", total=1.0), ctx)
    assert result["is_duplicate"]


def test_unverified_bank_always_needs_approval(ctx):
    invoice_id = _record(ctx, "PO-5004", [("FRT-DEC", 1, 1850.0)], vendor="V04")
    db.execute("UPDATE invoices SET status = 'approved_for_payment' WHERE id = ?", (invoice_id,))
    ctx.autonomy = "autonomous"
    reason = erp._payment_approval(erp.SchedulePayment(invoice_id=invoice_id), ctx)
    assert "not verified" in reason


def test_autonomous_pays_verified_vendor_under_limit(ctx):
    invoice_id = _record(ctx, "PO-5001", [("OAK-ST-01", 40, 52.0), ("OAK-DT-02", 10, 610.0)])
    ctx.autonomy = "autonomous"
    assert erp._payment_approval(erp.SchedulePayment(invoice_id=invoice_id), ctx) is None


# --- crm -------------------------------------------------------------------------------
def test_find_lead_matches_company_domain(ctx):
    result = crm.find_lead.fn(crm.FindLead(email="someone.else@urbanloft.example"), ctx)
    assert result["count"] == 1 and result["existing_leads"][0]["owner"] == "jordan.lee"


def test_free_mail_domain_does_not_match_other_people(ctx):
    db.execute("INSERT INTO leads (name, email, company_domain) VALUES ('A', 'a@gmail.com', 'gmail.com')")
    assert crm.find_lead.fn(crm.FindLead(email="b@gmail.com"), ctx)["count"] == 0


def test_upsert_updates_existing_lead(ctx):
    args = crm.UpsertLead(name="Rachel Kim", email="rachel.kim@urbanloft.example", company_domain="urbanloft.example",
                          message="towels", score=90, tier="A", status="qualified", owner="jordan.lee",
                          existing_lead_id=1)
    crm.upsert_lead.fn(args, ctx)
    assert db.query_one("SELECT score FROM leads WHERE id = 1")["score"] == 90
    assert db.query_one("SELECT COUNT(*) AS n FROM leads")["n"] == 1
