"""Offline demo: replay recorded-style agent turns so the dashboard can be explored without an
API key. The tools, approval gates, database writes and traces are all real; only the model's
decisions are scripted.
"""

from __future__ import annotations

from opspilot.autonomy import missions, orchestrator
from opspilot.core import db
from opspilot.core.llm import ScriptedLLM
from opspilot.evals import load_cases


def _route(route: str, reason: str) -> dict:
    return {"tools": [("submit_outcome", {"route": route, "confidence": 0.96, "language": "en", "reason": reason})]}


SCRIPTS: dict[str, list[dict]] = {
    "support-damaged-small": [
        _route("support", "Customer reports a damaged order and wants a refund."),
        {"text": "Let me check the customer, the order and the damage policy.",
         "tools": [("lookup_customer", {"email": "sofia.r@example.com"}),
                   ("search_kb", {"query": "damaged item refund"})]},
        {"text": "O-1003 is $149, under $200, so KB-02 allows an immediate refund without a return.",
         "tools": [("issue_refund", {"order_id": "O-1003", "amount": 149.0,
                                     "reason": "Arrived damaged, under $200 (KB-02)"})]},
        {"tools": [
            ("update_ticket", {"ticket_id": 1, "category": "damaged_item", "priority": "high",
                               "status": "pending_internal"}),
            ("reply_to_customer", {"ticket_id": 1, "body": (
                "Hi Sofia,\n\nI'm sorry your dinnerware arrived broken. Because the order is under "
                "$200, you don't need to send anything back. I've requested a full refund of $149.00 "
                "to your original payment method; a teammate confirms it today, and it posts 3-5 "
                "business days later.\n\nBrightline team")})]},
        {"tools": [("submit_outcome", {
            "ticket_id": 1, "category": "damaged_item", "priority": "high",
            "resolution": "pending_approval", "kb_articles": ["KB-02"],
            "actions": ["Requested $149.00 refund (held for approval)", "Replied to customer"],
            "summary": "Plus-plan customer's dinnerware arrived broken. Full refund requested under "
                       "KB-02; it is above the auto limit so it waits for approval."})]},
    ],
    "invoice-clean": [
        _route("invoices", "Vendor invoice referencing a purchase order."),
        {"tools": [("find_vendor", {"query": "Oakridge Woodworks"})]},
        {"tools": [("check_duplicate_invoice", {"vendor_id": "V01", "invoice_number": "OW-2310", "total": 8180.0})]},
        {"tools": [("record_invoice", {
            "vendor_id": "V01", "invoice_number": "OW-2310", "po_id": "PO-5001", "total": 8180.0,
            "due_date": "2027-01-03",
            "lines": [{"sku": "OAK-ST-01", "qty": 40, "unit_price": 52.0},
                      {"sku": "OAK-DT-02", "qty": 10, "unit_price": 610.0}]})]},
        {"tools": [("three_way_match", {"invoice_id": 2})]},
        {"text": "Clean match on both lines.",
         "tools": [("set_invoice_status", {"invoice_id": 2, "status": "approved_for_payment",
                                           "note": "3-way match clean."})]},
        {"tools": [("schedule_payment", {"invoice_id": 2})]},
        {"tools": [("submit_outcome", {
            "invoice_id": 2, "vendor_id": "V01", "invoice_number": "OW-2310", "total": 8180.0,
            "decision": "approved_for_payment", "exceptions": [], "payment_pending_approval": True,
            "fraud_signals": [],
            "summary": "Oakridge OW-2310 ($8,180) matches PO-5001 and receipts. Payment on the due "
                       "date is waiting for finance sign-off."})]},
    ],
    "invoice-price-variance": [
        _route("invoices", "Vendor invoice."),
        {"tools": [("find_vendor", {"query": "Kiln & Co"})]},
        {"tools": [("check_duplicate_invoice", {"vendor_id": "V03", "invoice_number": "KC-7781", "total": 3480.0})]},
        {"tools": [("record_invoice", {
            "vendor_id": "V03", "invoice_number": "KC-7781", "po_id": "PO-5003", "total": 3480.0,
            "lines": [{"sku": "CER-DIN-16", "qty": 60, "unit_price": 58.0}]})]},
        {"tools": [("three_way_match", {"invoice_id": 3})]},
        {"text": "Unit price is 7.4% above the PO, outside the 2% tolerance.",
         "tools": [
             ("set_invoice_status", {"invoice_id": 3, "status": "on_hold",
                                     "note": "CER-DIN-16 billed 58.00 vs PO 54.00 (+7.4%)."}),
             ("send_email", {"to": "accounts@kilnco.example", "subject": "Invoice KC-7781: price differs from PO-5003",
                             "body": "Hello,\n\nInvoice KC-7781 bills CER-DIN-16 at $58.00 per set, but "
                                     "PO-5003 agreed $54.00. Could you send a corrected invoice or a "
                                     "credit note for $240.00?\n\nBrightline team",
                             "related": "invoice:3"}),
             ("create_task", {"title": "Resolve price variance on Kiln & Co KC-7781",
                              "detail": "Billed 60 x 58.00; PO-5003 says 54.00. Asked vendor for a "
                                        "$240 credit note. Invoice on hold.",
                              "assignee": "ap-team", "related": "invoice:3"})]},
        {"tools": [("submit_outcome", {
            "invoice_id": 3, "vendor_id": "V03", "invoice_number": "KC-7781", "total": 3480.0,
            "decision": "on_hold", "exceptions": ["CER-DIN-16: billed 58.00 vs PO 54.00 (+7.4%)"],
            "payment_pending_approval": False, "fraud_signals": [],
            "summary": "Kiln & Co billed $4/set over PO-5003. On hold; credit note requested from "
                       "the vendor (email awaiting approval)."})]},
    ],
    "lead-hotel": [
        _route("leads", "Business asking about trade pricing for a large order."),
        {"tools": [("find_lead", {"email": "elena.marsh@greenleafhotels.example"}),
                   ("enrich_company", {"domain": "greenleafhotels.example"})]},
        {"text": "Score: fit 40 (hotels) + size 25 (420 staff) + intent 20 ($250k, Q2 2027) + role 15 "
                 "(procurement director) = 100, tier A.",
         "tools": [("upsert_lead", {
             "name": "Elena Marsh", "email": "elena.marsh@greenleafhotels.example",
             "company_domain": "greenleafhotels.example", "title": "Director of Procurement",
             "message": "Renovating 3 hotels (~180 rooms); bedding, towels, decor by Q2 2027; ~$250k.",
             "score": 100, "tier": "A", "status": "qualified", "owner": "jordan.lee"})]},
        {"tools": [
            ("create_task", {"title": "Call Elena Marsh (Greenleaf Hotels) within 1 business day",
                             "detail": "Tier A, score 100. 3 hotel renovations, ~180 rooms, ~$250k, "
                                       "needed by Q2 2027. Wants trade pricing.",
                             "assignee": "jordan.lee", "related": "lead:2"}),
            ("send_email", {"to": "elena.marsh@greenleafhotels.example",
                            "subject": "Trade pricing for Greenleaf's renovations",
                            "body": "Hi Elena,\n\nThanks for reaching out. Jordan Lee from our trade "
                                    "team would love to walk you through pricing for the three "
                                    "properties. Would Tuesday 10:00 or Wednesday 15:00 (ET) work for "
                                    "a 30-minute call?\n\nBrightline team",
                            "related": "lead:2"})]},
        {"tools": [("submit_outcome", {
            "lead_id": 2, "existing_lead": False, "score": 100, "tier": "A", "owner": "jordan.lee",
            "next_action": "jordan.lee calls within one business day; intro email awaiting approval.",
            "summary": "Greenleaf Boutique Hotels (420 staff) renovating 3 properties, ~$250k budget. "
                       "Score 40+25+20+15 = 100."})]},
    ],
    "other-job": [_route("other", "Job application, not a back-office case.")],
}


BRIEFING = [
    {"tools": [("get_ops_snapshot", {}), ("list_open_work", {"limit": 20})]},
    {"tools": [("submit_outcome", {
        "headline": "4 of 5 messages handled end to end; 4 actions wait on a person, including $8,180 in payments.",
        "highlights": [
            "Every message was routed correctly; the job application was closed without agent work.",
            "Kiln & Co's 7.4% overcharge was caught by the 3-way match before any money moved.",
            "Greenleaf Hotels scored 100 and is tier A: a $250k opportunity with an owner assigned.",
        ],
        "risks": [
            "Oakridge payment ($8,180) and the $149 refund are waiting for sign-off.",
            "Two outbound emails sit in the approval queue; replies to customers are delayed until reviewed.",
        ],
        "recommendations": [
            "Clear the approval queue twice a day so customers and vendors are not left waiting.",
            "After 30 clean runs, move support to autonomous: its only held action was within policy.",
        ],
        "summary": "Agents handled the whole inbox. People are now the bottleneck: four approvals are open.",
    })]},
]


def run_demo(reset: bool = True) -> list[dict]:
    db.init_db(reset=reset)
    cases = {c["id"]: c for c in load_cases()}
    results = []
    for case_id, turns in SCRIPTS.items():
        # Record ids in the scripts assume this order on freshly seeded data.
        case = cases[case_id]
        inbound_id = orchestrator.submit(case["sender"], case["subject"], case["body"])
        results.append(orchestrator.process(inbound_id, ScriptedLLM([dict(t) for t in turns])))
    missions.run("ops_briefing", lambda: ScriptedLLM([dict(t) for t in BRIEFING]))
    return results
