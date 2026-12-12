"""Template: Brightline Home Goods, a fictional home-goods brand that sells to consumers online
and to businesses wholesale (hotels, property managers, designers).

All names, emails and domains are made up.
"""

from __future__ import annotations

import sqlite3

from opspilot.core.policy import Limits, Owners, Policy

PROFILE = dict(
    name="Brightline Home Goods",
    industry="Home goods, DTC and wholesale",
    description=("It sells furniture, bedding and ceramics to consumers online and to businesses "
                 "through a trade program."),
    signoff="Brightline team",
    hourly_rate=32.0,
    daily_budget_usd=25.0,
    deal_value={"A": 25000.0, "B": 6000.0},
    accent="#23408e",
)

POLICY = Policy(
    limits=Limits(refund_assisted=50, refund_autonomous=250, payment_assisted=0, payment_autonomous=10000,
                  price_tolerance=0.02, sla_minutes=120, lead_followup_hours=48),
    owners=Owners(support_escalation="support-tier2", ap="ap-team", tier_a="jordan.lee", tier_b="sam.rivera"),
    rules={
        "support": [
            "Damaged items: follow KB-02. Furniture over $200 needs an inspection: create a task to book "
            "a courier pickup instead of refunding now.",
            "Returns past the 30-day window get no refund. Create a task for a store-credit decision and "
            "tell the customer it is being reviewed.",
            "Plus-plan customers who are upset get high priority.",
        ],
        "invoices": [
            "Freight invoices are only valid with a purchase order; never pay freight without one.",
        ],
        "leads": [
            "Rubric. Fit: hotels, property managers, interior designers, offices, co-working = 40; "
            "retailers or resellers = 10; anything else = 0.",
            "Rubric. Size: 200+ employees = 25; 20-199 = 15; under 20 or unknown = 5.",
            "Rubric. Intent: states volume, budget or timeline = 20; vague = 5.",
            "Rubric. Role: procurement, operations, owner, director or partner = 15; other = 5.",
            "Home-goods retailers asking for our price list or suppliers are competitors: disqualify.",
            "Trade terms: 15-25% off list price, $2,500 minimum order, net-30 after a credit check.",
        ],
    },
)

CUSTOMERS = [
    ("C001", "Maya Chen", "maya.chen@example.com", "plus", 1240.0, "2024-03-11"),
    ("C002", "Daniel Okafor", "daniel.okafor@example.com", "standard", 180.0, "2026-06-02"),
    ("C003", "Sofia Ramirez", "sofia.r@example.com", "plus", 2310.0, "2023-09-19"),
    ("C004", "Liam Novak", "liam.novak@example.com", "standard", 95.0, "2026-10-28"),
    ("C005", "Priya Shah", "priya.shah@example.com", "standard", 1700.0, "2025-01-07"),
]

ORDERS = [
    ("O-1001", "C001", "Oak Side Table", 129.00, "delivered", "2026-11-20", "2026-11-26"),
    ("O-1002", "C002", "Linen Duvet Set (Queen)", 89.00, "shipped", "2026-12-02", None),
    ("O-1003", "C003", "Ceramic Dinnerware Set (16 pc)", 149.00, "delivered", "2026-12-01", "2026-12-08"),
    ("O-1004", "C004", "Wool Throw Blanket", 39.00, "delivered", "2026-11-02", "2026-11-06"),
    ("O-1005", "C005", "Walnut Dining Table", 1290.00, "delivered", "2026-11-28", "2026-12-05"),
    ("O-1006", "C001", "Bath Towel Bundle", 45.00, "processing", "2026-12-09", None),
]

KB = [
    ("KB-01", "Returns and refunds policy",
     "Unused items can be returned within 30 days of delivery for a full refund to the original "
     "payment method. Refunds post 3-5 business days after we receive the item. Items returned "
     "after 30 days are not eligible for a refund; we may offer store credit at our discretion. "
     "Final-sale items cannot be returned.", "returns,refund,policy"),
    ("KB-02", "Damaged or defective items",
     "If an item arrives damaged, ask the customer for a photo. Orders under $200 get an "
     "immediate replacement or refund without a return. Furniture over $200 needs a damage "
     "inspection: we book a courier pickup and refund after inspection.", "damage,broken,defect"),
    ("KB-03", "Shipping times and tracking",
     "Standard shipping takes 3-7 business days and furniture 7-14 business days. A tracking "
     "link is emailed when the order ships. If tracking has not updated for 5 business days, "
     "open a carrier trace.", "shipping,delivery,tracking,late"),
    ("KB-04", "Changing or cancelling an order",
     "Orders can be changed or cancelled free of charge while their status is 'processing'. "
     "Once shipped, the customer must use the returns process.", "cancel,change,modify"),
    ("KB-05", "Furniture warranty",
     "All solid-wood furniture has a 1-year warranty against manufacturing defects. Normal wear, "
     "water damage and misuse are not covered.", "warranty,furniture,defect"),
    ("KB-06", "Wholesale and trade program",
     "Businesses (hotels, property managers, interior designers, offices) can join the trade "
     "program: 15-25% off list price, minimum order $2,500, net-30 terms after credit check. "
     "Inbound trade enquiries are handled by the sales team.", "wholesale,b2b,trade,bulk"),
    ("KB-07", "Account and password help",
     "Customers can reset their password from the sign-in page. Support never asks for a "
     "password or full card number. Email changes require verification from the old address.",
     "account,password,login"),
]

VENDORS = [
    ("V01", "Oakridge Woodworks", "ap@oakridge.example", 30, 1),
    ("V02", "Lumen Textiles", "billing@lumentextiles.example", 45, 1),
    ("V03", "Kiln & Co Ceramics", "accounts@kilnco.example", 30, 1),
    ("V04", "Pinecrest Logistics", "billing@pinecrest.example", 15, 0),
]

PURCHASE_ORDERS = [
    ("PO-5000", "V01", "closed", "2026-09-15"),
    ("PO-5001", "V01", "open", "2026-11-03"),
    ("PO-5002", "V02", "open", "2026-11-10"),
    ("PO-5003", "V03", "open", "2026-11-12"),
    ("PO-5004", "V04", "open", "2026-11-25"),
]

PO_LINES = [
    ("PO-5000", "OAK-ST-01", "Oak Side Table", 60, 52.00),
    ("PO-5001", "OAK-ST-01", "Oak Side Table", 40, 52.00),
    ("PO-5001", "OAK-DT-02", "Walnut Dining Table", 10, 610.00),
    ("PO-5002", "LIN-DUV-Q", "Linen Duvet Set Queen", 100, 31.50),
    ("PO-5002", "LIN-PIL-2", "Linen Pillowcase Pair", 200, 8.00),
    ("PO-5003", "CER-DIN-16", "Ceramic Dinnerware Set 16pc", 60, 54.00),
    ("PO-5004", "FRT-DEC", "December inbound freight", 1, 1850.00),
]

RECEIPTS = [
    ("PO-5000", "OAK-ST-01", 60, "2026-10-01"),
    ("PO-5001", "OAK-ST-01", 40, "2026-11-24"),
    ("PO-5001", "OAK-DT-02", 10, "2026-11-24"),
    ("PO-5002", "LIN-DUV-Q", 100, "2026-11-28"),
    ("PO-5002", "LIN-PIL-2", 150, "2026-11-28"),
    ("PO-5003", "CER-DIN-16", 60, "2026-12-01"),
    ("PO-5004", "FRT-DEC", 1, "2026-12-03"),
]

# One invoice already in the ledger, so a resubmission can be caught as a duplicate.
INVOICES = [
    ("V01", "OW-2291", "PO-5000", 3120.00, "USD", "paid", "2026-11-01", "Paid by ACH 2026-10-30"),
]
INVOICE_LINES = [(1, "OAK-ST-01", 60, 52.00)]

COMPANIES = [
    ("greenleafhotels.example", "Greenleaf Boutique Hotels", "hospitality", 420, "US", 68e6,
     "Operates 14 boutique hotels; renovating 3 properties in 2027."),
    ("nestandco.example", "Nest & Co Interiors", "interior design", 12, "US", 1.8e6,
     "Residential interior design studio."),
    ("urbanloft.example", "Urban Loft Apartments", "property management", 900, "US", 210e6,
     "Manages 6,000 furnished rental units."),
    ("tinycraft.example", "TinyCraft", "retail (marketplace seller)", 1, "US", 4e4,
     "One-person online shop reselling home decor."),
    ("cozycasa.example", "CozyCasa", "home goods retail", 300, "US", 55e6,
     "Direct competitor selling home goods online."),
]

LEADS = [
    ("Rachel Kim", "rachel.kim@urbanloft.example", "urbanloft.example", "Procurement Manager",
     "Looking at bedding for 200 units.", 82, "A", "contacted", "jordan.lee", "2026-10-14"),
]


def seed(conn: sqlite3.Connection) -> None:
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?)", CUSTOMERS)
    conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?)", ORDERS)
    conn.executemany("INSERT INTO kb_articles VALUES (?,?,?,?)", KB)
    conn.executemany("INSERT INTO vendors VALUES (?,?,?,?,?)", VENDORS)
    conn.executemany("INSERT INTO purchase_orders VALUES (?,?,?,?)", PURCHASE_ORDERS)
    conn.executemany("INSERT INTO po_lines VALUES (?,?,?,?,?)", PO_LINES)
    conn.executemany("INSERT INTO receipts VALUES (?,?,?,?)", RECEIPTS)
    conn.executemany(
        "INSERT INTO invoices (vendor_id, invoice_number, po_id, total, currency, status, "
        "due_date, notes) VALUES (?,?,?,?,?,?,?,?)",
        INVOICES,
    )
    conn.executemany("INSERT INTO invoice_lines VALUES (?,?,?,?)", INVOICE_LINES)
    conn.executemany("INSERT INTO companies VALUES (?,?,?,?,?,?,?)", COMPANIES)
    conn.executemany(
        "INSERT INTO leads (name, email, company_domain, title, message, score, tier, status, "
        "owner, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        LEADS,
    )


# --- offline demo: scripted agent decisions for some of the eval scenarios ------------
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


# --- offline demo: a month of review history, so trust has evidence to show -----------------
REFUND_ARGS = {"order_id": "O-1001", "amount": 35.0, "reason": "Late delivery goodwill (KB-03)"}
VENDOR_EMAIL = {"to": "billing@lumentextiles.example", "subject": "Invoice query", "body": "Hello, ...", "related": ""}
LEAD_EMAIL = {"to": "buyer@example.com", "subject": "Trade pricing", "body": "Hi, ...", "related": ""}
HISTORY = {
    "support": {"tool": "issue_refund", "args": REFUND_ARGS, "accepted": 23, "edited": 1, "corrected": 0},
    "invoices": {"tool": "send_email", "args": VENDOR_EMAIL, "accepted": 14, "edited": 2, "corrected": 2},
    "leads": {"tool": "send_email", "args": LEAD_EMAIL, "accepted": 8, "edited": 0, "corrected": 1},
}
LESSONS = [
    ("support", "edit", "proposing issue_refund for a damaged set",
     "Refund only the broken pieces at their unit price, not the whole set."),
    ("invoices", "rejection", "proposing send_email to a vendor about a price difference",
     "Don't. Copy ap-team on every vendor email so the thread isn't lost."),
]

