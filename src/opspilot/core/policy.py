"""Per-client policy: limits enforced by code, house rules followed by agents, and who owns
the hand-offs. Versioned like code: edit a draft, simulate it, publish it, roll back.

Limits are the hard edges no prompt can cross. House rules are plain language the business
owner writes ("Furniture over $200 needs an inspection before any refund"); they go into the
agent's instructions. Owners are where hand-offs land.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field, model_validator

from opspilot.core import db, events

AGENTS_WITH_RULES = ("support", "invoices", "leads")


class Limits(BaseModel):
    refund_assisted: float = Field(50, ge=0, description="Refunds above this wait for a person (assisted).")
    refund_autonomous: float = Field(250, ge=0, description="Refunds above this wait for a person (autonomous).")
    payment_assisted: float = Field(0, ge=0, description="Payments above this need sign-off (assisted). 0 = all.")
    payment_autonomous: float = Field(10000, ge=0, description="Payments above this need sign-off (autonomous).")
    price_tolerance: float = Field(0.02, ge=0, le=0.5, description="Allowed unit-price variance in the 3-way match.")
    sla_minutes: float = Field(120, gt=0, description="When a waiting ticket counts as overdue.")
    lead_followup_hours: float = Field(48, gt=0, description="When a qualified lead counts as stale.")

    @model_validator(mode="after")
    def _ordered(self) -> Limits:
        if self.refund_autonomous < self.refund_assisted:
            raise ValueError("refund_autonomous must be at least refund_assisted")
        if self.payment_autonomous < self.payment_assisted:
            raise ValueError("payment_autonomous must be at least payment_assisted")
        return self


class Owners(BaseModel):
    support_escalation: str = "support-tier2"
    ap: str = "ap-team"
    tier_a: str = "sales-lead"
    tier_b: str = "sales"


class Policy(BaseModel):
    limits: Limits = Field(default_factory=Limits)
    owners: Owners = Field(default_factory=Owners)
    rules: dict[str, list[str]] = Field(default_factory=lambda: {a: [] for a in AGENTS_WITH_RULES})

    def rules_for(self, agent: str) -> list[str]:
        return [r for r in self.rules.get(agent, []) if r.strip()]


# --- storage ---------------------------------------------------------------------------
def _row_to_dict(row: dict) -> dict:
    return {**row, "body": json.loads(row["body"])}


def active() -> Policy:
    row = db.query_one("SELECT body FROM policy_versions WHERE status = 'published' ORDER BY id DESC LIMIT 1")
    return Policy.model_validate_json(row["body"]) if row else Policy()


def active_version() -> dict | None:
    row = db.query_one("SELECT * FROM policy_versions WHERE status = 'published' ORDER BY id DESC LIMIT 1")
    return _row_to_dict(row) if row else None


def draft() -> dict | None:
    row = db.query_one("SELECT * FROM policy_versions WHERE status = 'draft' ORDER BY id DESC LIMIT 1")
    return _row_to_dict(row) if row else None


def save_draft(body: Policy | dict, author: str, note: str = "") -> dict:
    policy = body if isinstance(body, Policy) else Policy.model_validate(body)
    text = policy.model_dump_json()
    existing = draft()
    if existing:
        db.execute("UPDATE policy_versions SET body = ?, author = ?, note = ? WHERE id = ?",
                   (text, author, note, existing["id"]))
        return draft()
    db.execute("INSERT INTO policy_versions (body, status, author, note) VALUES (?, 'draft', ?, ?)",
               (text, author, note))
    return draft()


def discard_draft() -> None:
    db.execute("DELETE FROM policy_versions WHERE status = 'draft'")


def publish(author: str, note: str = "", body: Policy | dict | None = None) -> dict:
    """Publish the draft (or the given body) as the new active policy."""
    if body is not None:
        save_draft(body, author, note)
    current = draft()
    if not current:
        raise ValueError("there is no draft to publish")
    Policy.model_validate(current["body"])
    before = active()
    db.execute("UPDATE policy_versions SET status = 'archived' WHERE status = 'published'")
    db.execute(
        "UPDATE policy_versions SET status = 'published', author = ?, note = ?, "
        "published_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?",
        (author, note or current["note"], current["id"]),
    )
    changes = diff(before.model_dump(), current["body"])
    events.emit("policy", f"policy v{current['id']} published by {author}: {len(changes)} change(s)",
                ref=f"policy:{current['id']}", level="warning")
    db.audit(author, "policy.published", {"version": current["id"], "changes": changes})
    return active_version()


def rollback(version_id: int, author: str) -> dict:
    row = db.query_one("SELECT body FROM policy_versions WHERE id = ?", (version_id,))
    if not row:
        raise LookupError(f"policy version {version_id} not found")
    discard_draft()
    save_draft(json.loads(row["body"]), author, f"Rollback to v{version_id}")
    return publish(author, f"Rollback to v{version_id}")


def versions() -> list[dict]:
    rows = db.query("SELECT id, status, author, note, created_at, published_at FROM policy_versions "
                    "WHERE status != 'draft' ORDER BY id DESC")
    return rows


def seed(policy: Policy, author: str = "template") -> None:
    if not db.query_one("SELECT id FROM policy_versions LIMIT 1"):
        db.execute("INSERT INTO policy_versions (body, status, author, note, published_at) "
                   "VALUES (?, 'published', ?, 'Initial policy', strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                   (policy.model_dump_json(), author))


# --- diff --------------------------------------------------------------------------------
def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, inner in value.items():
            out.update(_flatten(inner, f"{prefix}.{key}" if prefix else key))
        return out
    return {prefix: value}


def diff(before: dict, after: dict) -> list[dict]:
    """Field-level changes between two policy bodies, for review before publishing."""
    a, b = _flatten(before), _flatten(after)
    changes = []
    for key in sorted(set(a) | set(b)):
        if a.get(key) != b.get(key):
            changes.append({"field": key, "before": a.get(key), "after": b.get(key)})
    return changes
