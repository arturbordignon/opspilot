"""SQLite storage for the demo business (the "client systems") and the agent platform.

Every call opens its own connection, so the API's worker threads never share one.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from opspilot.core import workspace

SCHEMA = """
-- Client systems: helpdesk, shop, ERP, CRM, email -------------------------------
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY, name TEXT, email TEXT UNIQUE, plan TEXT,
    lifetime_value REAL, created_at TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY, customer_id TEXT, product TEXT, amount REAL,
    status TEXT, ordered_at TEXT, delivered_at TEXT
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, customer_email TEXT, subject TEXT, body TEXT,
    status TEXT DEFAULT 'open', category TEXT, priority TEXT, assigned_to TEXT,
    sla_checked_at TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ticket_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER, body TEXT, author TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS refunds (
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, amount REAL, reason TEXT,
    status TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS kb_articles (id TEXT PRIMARY KEY, title TEXT, body TEXT, tags TEXT);
CREATE TABLE IF NOT EXISTS vendors (
    id TEXT PRIMARY KEY, name TEXT, email TEXT, payment_terms_days INTEGER, bank_verified INTEGER
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    id TEXT PRIMARY KEY, vendor_id TEXT, status TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS po_lines (
    po_id TEXT, sku TEXT, description TEXT, qty INTEGER, unit_price REAL
);
CREATE TABLE IF NOT EXISTS receipts (po_id TEXT, sku TEXT, qty_received INTEGER, received_at TEXT);
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT, vendor_id TEXT, invoice_number TEXT, po_id TEXT,
    total REAL, currency TEXT, status TEXT, due_date TEXT, notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS invoice_lines (invoice_id INTEGER, sku TEXT, qty INTEGER, unit_price REAL);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id INTEGER, amount REAL, scheduled_for TEXT,
    status TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS companies (
    domain TEXT PRIMARY KEY, name TEXT, industry TEXT, employees INTEGER, country TEXT,
    annual_revenue_usd REAL, notes TEXT
);
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT, company_domain TEXT,
    title TEXT, message TEXT, score INTEGER, tier TEXT, status TEXT DEFAULT 'new',
    owner TEXT, followed_up_at TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT, to_addr TEXT, subject TEXT, body TEXT,
    status TEXT, related TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, detail TEXT, assignee TEXT,
    related TEXT, status TEXT DEFAULT 'open', created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Agent platform: inbound queue, runs, trace steps, approvals, audit -------------
CREATE TABLE IF NOT EXISTS inbound (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT, subject TEXT, body TEXT, status TEXT,
    source TEXT DEFAULT 'api', route TEXT, router_run_id INTEGER, run_id INTEGER, error TEXT,
    attempts INTEGER DEFAULT 0, next_attempt_at REAL DEFAULT 0,
    created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS a2a_tasks (
    id TEXT PRIMARY KEY, context_id TEXT, inbound_id INTEGER, message TEXT,
    created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, level TEXT DEFAULT 'info', agent TEXT,
    message TEXT, ref TEXT, created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS missions (
    name TEXT PRIMARY KEY, enabled INTEGER, interval_s INTEGER, last_run_at REAL DEFAULT 0,
    last_status TEXT, last_result TEXT, runs INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS briefings (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, headline TEXT, content TEXT,
    created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, parent_id INTEGER, agent TEXT, status TEXT,
    channel TEXT, input TEXT, outcome TEXT, error TEXT,
    input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0, cost_usd REAL DEFAULT 0,
    started_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), ended_at TEXT, duration_ms INTEGER
);
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, idx INTEGER, kind TEXT, name TEXT,
    input TEXT, output TEXT, is_error INTEGER DEFAULT 0, input_tokens INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0, duration_ms INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
-- mode 'gate': the action waits for a person. mode 'shadow': the action was only recorded, and a
-- person says whether they agree (calibration before the agent is trusted to act).
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, agent TEXT, tool TEXT, args TEXT,
    reason TEXT, mode TEXT DEFAULT 'gate', status TEXT DEFAULT 'pending', result TEXT,
    original_args TEXT, decided_by TEXT, note TEXT,
    created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), decided_at TEXT
);
CREATE TABLE IF NOT EXISTS policy_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT, status TEXT, author TEXT, note TEXT,
    created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), published_at TEXT
);
CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT, source TEXT, situation TEXT, correction TEXT,
    approval_id INTEGER, run_id INTEGER, active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER UNIQUE, agent TEXT, kind TEXT,
    billable_usd REAL, ai_cost_usd REAL, minutes_saved REAL, money_protected_usd REAL,
    pipeline_usd REAL, detail TEXT, created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT, action TEXT, detail TEXT,
    created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""


def db_path() -> Path:
    """The current workspace's database."""
    return workspace.db_path()


@contextmanager
def connect(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = path or db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def query(sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def query_one(sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: tuple | dict = ()) -> int:
    """Run a write and return the new row id."""
    with connect() as conn:
        return conn.execute(sql, params).lastrowid or 0


def audit(actor: str, action: str, detail: dict[str, Any] | str) -> None:
    text = detail if isinstance(detail, str) else json.dumps(detail, default=str)
    execute("INSERT INTO audit_log (actor, action, detail) VALUES (?, ?, ?)", (actor, action, text))


def init_db(reset: bool = False) -> None:
    """Create the current workspace's tables; seed them from its template when empty."""
    path = db_path()
    if reset:
        for suffix in ("", "-wal", "-shm"):
            Path(f"{path}{suffix}").unlink(missing_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        empty = conn.execute("SELECT COUNT(*) FROM policy_versions").fetchone()[0] == 0
    if empty:
        from opspilot.demo.templates import seed_workspace

        seed_workspace(workspace.profile().template)
