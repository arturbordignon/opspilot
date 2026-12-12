"""What-if simulator: see what a policy or autonomy change would have done, before making it.

It takes every write action agents proposed in the window (from the traces), and re-runs the
policy gate on it under the candidate settings: would it have run on its own, waited for a
person, or only been recorded? No model calls, no side effects, seconds to run.
"""

from __future__ import annotations

import json
from collections import defaultdict

from pydantic import ValidationError

from opspilot.core import db, state
from opspilot.core.config import get_settings
from opspilot.core.policy import Policy
from opspilot.core.tools import REGISTRY, ToolContext, ToolError

OUTCOME = {"tool": "auto", "approval": "held", "simulated": "recorded"}


def _money(tool: str, args: dict) -> float:
    if tool == "issue_refund":
        return float(args.get("amount") or 0)
    if tool == "schedule_payment":
        row = db.query_one("SELECT total FROM invoices WHERE id = ?", (args.get("invoice_id"),))
        return float(row["total"]) if row else 0.0
    return 0.0


def simulate(candidate: Policy, autonomy: dict[str, str] | None = None, days: int = 30) -> dict:
    autonomy = {**{a: state.autonomy(a) for a in state.AGENTS_WITH_AUTONOMY}, **(autonomy or {})}
    write_tools = [n for n, t in REGISTRY.items() if t.risk == "write"]
    marks = ",".join("?" * len(write_tools))
    steps = db.query(
        f"SELECT s.id, s.run_id, s.kind, s.name, s.input, r.agent FROM steps s JOIN runs r ON r.id = s.run_id "
        f"WHERE s.kind IN ('tool', 'approval', 'simulated') AND s.is_error = 0 AND s.name IN ({marks}) "
        f"AND julianday(s.created_at) >= julianday('now', ?) ORDER BY s.id",
        (*write_tools, f"-{days} days"),
    )
    settings = get_settings()
    per_agent: dict[str, dict] = defaultdict(lambda: {"actions": 0, "before": defaultdict(int),
                                                      "after": defaultdict(int)})
    changes, unreviewed_before, unreviewed_after = [], 0.0, 0.0
    for step in steps:
        tool = REGISTRY[step["name"]]
        try:
            args = tool.input_model.model_validate(json.loads(step["input"]))
        except (ValidationError, ValueError):
            continue
        level = autonomy.get(step["agent"], "assisted")
        ctx = ToolContext(None, step["agent"], settings, autonomy=level, policy=candidate)
        if level == "shadow":
            after = "recorded"
        else:
            try:
                reason = tool.needs_approval(args, ctx) if tool.needs_approval else None
            except ToolError:
                reason = "would fail its checks"
            after = "held" if reason else "auto"
        before = OUTCOME[step["kind"]]
        money = _money(step["name"], args.model_dump())
        unreviewed_before += money if before == "auto" else 0
        unreviewed_after += money if after == "auto" else 0
        bucket = per_agent[step["agent"]]
        bucket["actions"] += 1
        bucket["before"][before] += 1
        bucket["after"][after] += 1
        if before != after:
            changes.append({"run_id": step["run_id"], "agent": step["agent"], "tool": step["name"],
                            "args": args.model_dump(), "before": before, "after": after, "amount": money})
    return {
        "days": days, "actions": len(steps),
        "agents": {a: {"actions": v["actions"], "before": dict(v["before"]), "after": dict(v["after"])}
                   for a, v in per_agent.items()},
        "changed": len(changes), "examples": changes[:25],
        "money_without_review": {"before": round(unreviewed_before, 2), "after": round(unreviewed_after, 2)},
        "held_before": sum(v["before"].get("held", 0) for v in per_agent.values()),
        "held_after": sum(v["after"].get("held", 0) for v in per_agent.values()),
    }
