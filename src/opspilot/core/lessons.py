"""The learning loop: every correction a person makes becomes a lesson the agent reads.

When a reviewer rejects an action, edits it before approving, or disagrees with a shadow
decision, the correction is stored here. The latest active lessons for an agent go into its
instructions on every run, and each one can be exported as a draft eval case so the fix is
tested from then on.
"""

from __future__ import annotations

import json

from opspilot.core import db, events

MAX_IN_PROMPT = 8


def describe(tool: str, args: dict) -> str:
    keys = ("order_id", "invoice_id", "amount", "to", "subject", "tier")
    shown = ", ".join(f"{k}={args[k]}" for k in keys if k in args)
    return f"{tool}({shown})"


def record(agent: str, source: str, situation: str, correction: str, *,
           approval_id: int | None = None, run_id: int | None = None) -> int:
    lesson_id = db.execute(
        "INSERT INTO lessons (agent, source, situation, correction, approval_id, run_id) VALUES (?,?,?,?,?,?)",
        (agent, source, situation, correction.strip(), approval_id, run_id),
    )
    events.emit("lesson", f"learned: {correction.strip()[:120]}", agent=agent, ref=f"lesson:{lesson_id}",
                level="success")
    return lesson_id


def add_manual(agent: str, correction: str, author: str) -> int:
    return record(agent, "manual", f"written by {author}", correction)


def for_agent(agent: str, limit: int = MAX_IN_PROMPT) -> list[dict]:
    return db.query("SELECT * FROM lessons WHERE agent = ? AND active = 1 ORDER BY id DESC LIMIT ?",
                    (agent, limit))


def list_all() -> list[dict]:
    return db.query("SELECT * FROM lessons ORDER BY id DESC")


def set_active(lesson_id: int, active: bool) -> None:
    db.execute("UPDATE lessons SET active = ? WHERE id = ?", (int(active), lesson_id))


def as_prompt(agent: str) -> str:
    items = for_agent(agent)
    if not items:
        return ""
    lines = [f"- When {x['situation']}: {x['correction']}" for x in reversed(items)]
    return "## Lessons from your team\nPeople corrected these before. Apply them.\n" + "\n".join(lines)


def to_eval_case(lesson_id: int) -> dict:
    """Draft an eval case from the message that led to the corrected action."""
    lesson = db.query_one("SELECT * FROM lessons WHERE id = ?", (lesson_id,))
    if not lesson:
        raise LookupError(f"lesson {lesson_id} not found")
    approval = db.query_one("SELECT * FROM approvals WHERE id = ?", (lesson["approval_id"],)) \
        if lesson["approval_id"] else None
    inbound = db.query_one("SELECT * FROM inbound WHERE run_id = ?", (lesson["run_id"],)) \
        if lesson["run_id"] else None
    expect: dict = {"route": lesson["agent"]}
    if approval and approval["status"] in ("rejected", "disagreed"):
        expect["must_not_call"] = [approval["tool"]]
    return {
        "id": f"lesson-{lesson_id}",
        "title": lesson["correction"][:80],
        "sender": inbound["sender"] if inbound else "",
        "subject": inbound["subject"] if inbound else "",
        "body": inbound["body"] if inbound else "",
        "expect": expect,
        "_note": "Draft from a reviewer's correction. Check the expectations, then add it to evals/cases.json.",
        "_lesson": {"situation": lesson["situation"], "correction": lesson["correction"],
                    "args": json.loads(approval["args"]) if approval else None},
    }
