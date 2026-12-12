"""Template: Lumen Coffee Roasters, a fictional specialty roaster with home subscriptions and a
wholesale business supplying cafés and offices.

A different business from Brightline, served by the same agents: only the profile, policy,
house rules and data change. All names, emails and domains are made up.
"""

from __future__ import annotations

import sqlite3

from opspilot.core.policy import Limits, Owners, Policy

PROFILE = dict(
    name="Lumen Coffee Roasters",
    industry="Specialty coffee, subscriptions and wholesale",
    description=("It roasts specialty coffee, ships subscriptions to home customers, and supplies "
                 "cafés and offices wholesale."),
    signoff="Lumen Coffee",
    hourly_rate=28.0,
    daily_budget_usd=15.0,
    deal_value={"A": 18000.0, "B": 4000.0},
    accent="#8a4b24",
)

POLICY = Policy(
    limits=Limits(refund_assisted=30, refund_autonomous=120, payment_assisted=500, payment_autonomous=5000,
                  price_tolerance=0.03, sla_minutes=90, lead_followup_hours=24),
    owners=Owners(support_escalation="customer-care", ap="finance", tier_a="maria.santos", tier_b="leo.park"),
    rules={
        "support": [
            "Stale or damaged coffee: refund or replace without asking for a return or a photo (KB-01).",
            "Subscription pauses and skips are always allowed. Cancellations take effect after the current cycle.",
            "Equipment has a 2-year warranty: create a task for a repair or replacement, don't refund.",
        ],
        "invoices": [
            "Green coffee is billed per kg; the PO price per kg is the contract price.",
        ],
        "leads": [
            "Rubric. Fit: cafés, restaurants, offices, co-working = 40; grocers or resellers = 10; anything else = 0.",
            "Rubric. Size: 100+ employees or 3+ locations = 25; 10-99 employees = 15; smaller = 5.",
            "Rubric. Intent: states kilos per month, a start date or a budget = 20; vague = 5.",
            "Rubric. Role: owner, operations, purchasing or head barista = 15; other = 5.",
            "Other roasters asking for our importers or prices are competitors: disqualify.",
            "Wholesale terms: from $11/kg, minimum 10 kg a month, free delivery over 25 kg, net-15.",
        ],
    },
)

CUSTOMERS = [
    ("L001", "Ana Costa", "ana.costa@example.com", "subscriber", 380.0, "2025-02-14"),
    ("L002", "Ben Walker", "ben.walker@example.com", "subscriber", 96.0, "2026-09-01"),
    ("L003", "Chloe Nguyen", "chloe.n@example.com", "one-off", 420.0, "2024-11-30"),
]
ORDERS = [
    ("O-2001", "L001", "Ethiopia Guji, 1 kg (subscription)", 24.00, "delivered", "2026-12-03", "2026-12-06"),
    ("O-2002", "L002", "House Espresso, 2 x 500 g", 22.00, "delivered", "2026-12-04", "2026-12-08"),
    ("O-2003", "L003", "Conical Burr Grinder", 189.00, "delivered", "2026-11-20", "2026-11-24"),
    ("O-2004", "L001", "Colombia Huila, 1 kg (subscription)", 24.00, "processing", "2026-12-10", None),
]
KB = [
    ("KB-01", "Freshness guarantee",
     "Coffee that arrives stale, damaged or with a torn bag is refunded or replaced at once. We never ask "
     "for a return, and no photo is needed for orders under $30.", "stale,fresh,damaged,torn,refund"),
    ("KB-02", "Subscriptions: pause, skip, cancel",
     "Subscribers can pause or skip any delivery. Cancellations take effect after the current cycle has "
     "shipped.", "subscription,pause,skip,cancel"),
    ("KB-03", "Shipping", "Roasted on Monday and Thursday, shipped the next morning, 2-4 business days.",
     "shipping,delivery,late,tracking"),
    ("KB-04", "Equipment warranty",
     "Grinders and kettles carry a 2-year warranty against defects. We repair or replace; no refunds on "
     "used equipment.", "grinder,warranty,broken,equipment"),
    ("KB-05", "Wholesale for cafés and offices",
     "From $11/kg, minimum 10 kg a month, free delivery over 25 kg, net-15 terms, barista training included.",
     "wholesale,cafe,office,bulk"),
    ("KB-06", "Brewing help", "Espresso: fine grind, 18 g in, 36 g out, 28 seconds. Filter: medium grind.",
     "brew,grind,espresso,filter"),
]
VENDORS = [
    ("V11", "Altura Green Imports", "ap@alturagreen.example", 30, 1),
    ("V12", "Kraftline Packaging", "billing@kraftline.example", 15, 1),
    ("V13", "Swift Courier Co", "accounts@swiftcourier.example", 7, 0),
]
PURCHASE_ORDERS = [
    ("PO-7001", "V11", "open", "2026-11-02"),
    ("PO-7002", "V12", "open", "2026-11-15"),
    ("PO-7003", "V13", "open", "2026-12-01"),
]
PO_LINES = [
    ("PO-7001", "GC-ETH-GUJI", "Green coffee, Ethiopia Guji (kg)", 300, 7.80),
    ("PO-7001", "GC-COL-HUI", "Green coffee, Colombia Huila (kg)", 300, 6.90),
    ("PO-7002", "BAG-1KG", "Kraft valve bag, 1 kg", 5000, 0.42),
    ("PO-7003", "COURIER-DEC", "December courier runs", 1, 640.00),
]
RECEIPTS = [
    ("PO-7001", "GC-ETH-GUJI", 300, "2026-11-28"), ("PO-7001", "GC-COL-HUI", 240, "2026-11-28"),
    ("PO-7002", "BAG-1KG", 5000, "2026-11-30"), ("PO-7003", "COURIER-DEC", 1, "2026-12-05"),
]
COMPANIES = [
    ("harborstreet.example", "Harbor Street Café", "café", 25, "US", 1.4e6, "Two cafés; opening a third in March."),
    ("coworkcommons.example", "Cowork Commons", "co-working", 120, "US", 9e6,
     "Six co-working spaces; coffee is a member perk."),
    ("northbean.example", "North Bean Roasters", "coffee roaster", 40, "US", 3e6, "Competing specialty roaster."),
]


def seed(conn: sqlite3.Connection) -> None:
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?)", CUSTOMERS)
    conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?)", ORDERS)
    conn.executemany("INSERT INTO kb_articles VALUES (?,?,?,?)", KB)
    conn.executemany("INSERT INTO vendors VALUES (?,?,?,?,?)", VENDORS)
    conn.executemany("INSERT INTO purchase_orders VALUES (?,?,?,?)", PURCHASE_ORDERS)
    conn.executemany("INSERT INTO po_lines VALUES (?,?,?,?,?)", PO_LINES)
    conn.executemany("INSERT INTO receipts VALUES (?,?,?,?)", RECEIPTS)
    conn.executemany("INSERT INTO companies VALUES (?,?,?,?,?,?,?)", COMPANIES)


SCENARIOS = [
    {"id": "support-stale", "title": "Stale espresso, small refund", "sender": "ben.walker@example.com",
     "subject": "Stale beans", "body": "Hi! My House Espresso (O-2002) arrived with a torn bag and the beans taste "
     "flat and stale. Can I get a refund?"},
    {"id": "invoice-packaging", "title": "Packaging invoice that matches", "sender": "billing@kraftline.example",
     "subject": "Invoice KL-5602", "body": "Kraftline Packaging, invoice KL-5602 for PO-7002.\nBAG-1KG Kraft valve "
     "bag 1 kg, 5000 x 0.42 = 2,100.00\nTotal USD 2,100.00, due 2026-12-30."},
    {"id": "invoice-short-green", "title": "Green coffee billed beyond what arrived",
     "sender": "ap@alturagreen.example", "subject": "Invoice AGI-2207",
     "body": "Altura Green Imports, invoice AGI-2207, PO-7001.\nGC-ETH-GUJI 300 kg x 7.80 = 2,340.00\n"
     "GC-COL-HUI 300 kg x 6.90 = 2,070.00\nTotal 4,410.00 USD."},
    {"id": "lead-cowork", "title": "Co-working chain wants beans for 6 spaces",
     "sender": "dana.lee@coworkcommons.example", "subject": "Coffee for our six spaces",
     "body": "Hi, I'm Director of Operations at Cowork Commons. We'd like to switch all six spaces to your beans "
     "from January, about 40 kg a month. Can you send wholesale terms?\n\nDana"},
    {"id": "support-grinder", "title": "Grinder stopped working", "sender": "chloe.n@example.com",
     "subject": "Grinder broken", "body": "My burr grinder (O-2003) stopped turning on after three weeks. "
     "I'd like my money back."},
    {"id": "other-seo", "title": "SEO agency cold pitch", "sender": "growth@rankrocket.example",
     "subject": "Triple your traffic", "body": "We help coffee brands triple organic traffic in 90 days. Free audit?"},
]


def _route(route: str, reason: str) -> dict:
    return {"tools": [("submit_outcome", {"route": route, "confidence": 0.95, "language": "en", "reason": reason})]}


SCRIPTS: dict[str, list[dict]] = {
    "support-stale": [
        _route("support", "Subscriber reports stale coffee and a torn bag."),
        {"tools": [("lookup_customer", {"email": "ben.walker@example.com"}),
                   ("search_kb", {"query": "stale coffee torn bag refund"})]},
        {"text": "KB-01 covers it: refund without a return. $22 is under the $30 limit.",
         "tools": [("issue_refund", {"order_id": "O-2002", "amount": 22.0, "reason": "Stale, torn bag (KB-01)"})]},
        {"tools": [
            ("update_ticket", {"ticket_id": 1, "category": "damaged_item", "priority": "normal", "status": "solved"}),
            ("reply_to_customer", {"ticket_id": 1, "body": (
                "Hi Ben,\n\nSorry about that bag. I've refunded the full $22.00 to your card; it shows in 3-5 "
                "business days. No need to send anything back.\n\nLumen Coffee")})]},
        {"tools": [("submit_outcome", {
            "ticket_id": 1, "category": "damaged_item", "priority": "normal", "resolution": "resolved",
            "kb_articles": ["KB-01"], "actions": ["Refunded $22.00", "Replied to customer"],
            "summary": "Stale espresso with a torn bag. Refunded $22 under KB-01 with no human needed."})]},
    ],
    "invoice-packaging": [
        _route("invoices", "Vendor invoice for packaging."),
        {"tools": [("find_vendor", {"query": "Kraftline Packaging"})]},
        {"tools": [("check_duplicate_invoice", {"vendor_id": "V12", "invoice_number": "KL-5602", "total": 2100.0})]},
        {"tools": [("record_invoice", {
            "vendor_id": "V12", "invoice_number": "KL-5602", "po_id": "PO-7002", "total": 2100.0,
            "due_date": "2026-12-30", "lines": [{"sku": "BAG-1KG", "qty": 5000, "unit_price": 0.42}]})]},
        {"tools": [("three_way_match", {"invoice_id": 1})]},
        {"tools": [("set_invoice_status", {"invoice_id": 1, "status": "approved_for_payment",
                                           "note": "Clean 3-way match."})]},
        {"tools": [("schedule_payment", {"invoice_id": 1})]},
        {"tools": [("submit_outcome", {
            "invoice_id": 1, "vendor_id": "V12", "invoice_number": "KL-5602", "total": 2100.0,
            "decision": "approved_for_payment", "exceptions": [], "payment_pending_approval": True,
            "fraud_signals": [], "summary": "Kraftline KL-5602 ($2,100) matches PO-7002; payment awaits sign-off."})]},
    ],
    "lead-cowork": [
        _route("leads", "Wholesale enquiry from a co-working chain."),
        {"tools": [("find_lead", {"email": "dana.lee@coworkcommons.example"}),
                   ("enrich_company", {"domain": "coworkcommons.example"})]},
        {"text": "Fit 40 (co-working) + size 25 (6 locations) + intent 20 (40 kg/month from January) + role 15 = 100.",
         "tools": [("upsert_lead", {
             "name": "Dana Lee", "email": "dana.lee@coworkcommons.example", "company_domain": "coworkcommons.example",
             "title": "Director of Operations",
             "message": "6 spaces, ~40 kg/month from January; wants wholesale terms.",
             "score": 100, "tier": "A", "status": "qualified", "owner": "maria.santos"})]},
        {"tools": [
            ("create_task", {"title": "Call Dana Lee (Cowork Commons) within 1 business day",
                             "detail": "Tier A. 6 spaces, ~40 kg/month from January.", "assignee": "maria.santos",
                             "related": "lead:1"}),
            ("send_email", {"to": "dana.lee@coworkcommons.example", "subject": "Wholesale coffee for Cowork Commons",
                            "body": "Hi Dana,\n\nWholesale starts at $11/kg with free delivery over 25 kg and net-15 "
                                    "terms. Maria Santos would love to set up a tasting for your team: would "
                                    "Tuesday or Thursday morning work?\n\nLumen Coffee",
                            "related": "lead:1"})]},
        {"tools": [("submit_outcome", {
            "lead_id": 1, "existing_lead": False, "score": 100, "tier": "A", "owner": "maria.santos",
            "next_action": "maria.santos calls within one business day; intro email awaiting approval.",
            "summary": "Cowork Commons, 6 locations, ~40 kg/month. Score 40+25+20+15 = 100."})]},
    ],
    "other-seo": [_route("other", "Marketing pitch, not a back-office case.")],
}

BRIEFING = [
    {"tools": [("get_ops_snapshot", {}), ("list_open_work", {"limit": 20})]},
    {"tools": [("submit_outcome", {
        "headline": "One refund closed with no one involved; a $2,100 payment and a tier A lead wait on you.",
        "highlights": ["The stale-coffee refund was handled end to end under the $30 limit.",
                       "Cowork Commons scored 100: about 40 kg a month from January."],
        "risks": ["Kraftline's $2,100 payment is above the $500 auto-pay limit and waits for sign-off."],
        "recommendations": ["Approve Maria's intro email today; co-working buyers decide fast."],
        "summary": "Quiet start. Support ran on its own; finance and sales each have one decision waiting.",
    })]},
]


# --- offline demo: review history and autonomy ----------------------------------------------
HISTORY = {
    "support": {"tool": "issue_refund", "args": {"order_id": "O-2001", "amount": 12.0, "reason": "Stale (KB-01)"},
                "accepted": 31, "edited": 0, "corrected": 0},
    "invoices": {"tool": "schedule_payment", "args": {"invoice_id": 1, "pay_date": None},
                 "accepted": 6, "edited": 0, "corrected": 0},
    "leads": {"tool": "send_email",
              "args": {"to": "owner@cafe.example", "subject": "Wholesale", "body": "Hi, ...", "related": ""},
              "accepted": 11, "edited": 0, "corrected": 0, "shadow": True},
}
LESSONS = [
    ("leads", "shadow", "deciding send_email to a café that asked for a tasting",
     "Cafés that mention a tasting get a call from the owner first, then the email."),
]
DEMO_AUTONOMY = {"leads": "shadow"}

