"""Demo data for "Brightline Home Goods", a fictional home-goods brand that sells to
consumers online and to businesses wholesale. All names, emails and domains are made up.
"""

from __future__ import annotations

import sqlite3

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
