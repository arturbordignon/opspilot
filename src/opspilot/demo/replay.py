"""Offline demo: replay scripted agent turns so the product can be explored without an API key.

The tools, policy gate, approval queue, ledger, database writes and traces are all real; only
the model's decisions are scripted. Each demo client is reset and replayed in its own
workspace.
"""

from __future__ import annotations

import json

from opspilot.autonomy import missions, orchestrator
from opspilot.core import db, lessons, state, workspace
from opspilot.core.llm import ScriptedLLM
from opspilot.demo.templates import DEMO_WORKSPACES, TEMPLATES, create_workspace


def replay_workspace(slug: str, template_key: str, upto: int | None = None) -> list[dict]:
    """Reset a demo client and replay its scripted cases (the first `upto` of them, if given)."""
    template = TEMPLATES[template_key]
    create_workspace(slug, template_key, reset=True)
    cases = {c["id"]: c for c in template.scenarios()}
    results = []
    with workspace.use(slug):
        # Record ids in the scripts assume this order on freshly seeded data.
        for case_id, turns in list(template.scripts.items())[:upto]:
            case = cases[case_id]
            inbound_id = orchestrator.submit(case["sender"], case["subject"], case["body"])
            results.append(orchestrator.process(inbound_id, ScriptedLLM([dict(t) for t in turns])))
        seed_history(template)
        if template.briefing:
            missions.run("ops_briefing", lambda: ScriptedLLM([dict(t) for t in template.briefing]))
    return results


def seed_history(template) -> None:
    """Demo only: a month of decisions people made about each agent's work, spread over 30 days."""
    for agent, h in template.history.items():
        shadow = h.get("shadow", False)
        outcomes = (["accepted"] * h["accepted"] + ["edited"] * h["edited"] + ["corrected"] * h["corrected"])
        for i, kind in enumerate(outcomes):
            days_ago = 29 - (i * 28 / max(len(outcomes), 1))
            status = {"accepted": "agreed" if shadow else "executed", "edited": "executed",
                      "corrected": "disagreed" if shadow else "rejected"}[kind]
            doubled = {**h["args"], "amount": (h["args"].get("amount") or 0) * 2}
            original = json.dumps(doubled) if kind == "edited" else None
            db.execute(
                "INSERT INTO approvals (agent, tool, args, reason, mode, status, original_args, decided_by, "
                "created_at, decided_at) VALUES (?, ?, ?, 'demo history', ?, ?, ?, 'ops.lead', "
                "strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?), strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?))",
                (agent, h["tool"], json.dumps(h["args"]), "shadow" if shadow else "gate", status, original,
                 f"-{days_ago:.2f} days", f"-{days_ago - 0.1:.2f} days"))
    for agent, source, situation, correction in template.lessons:
        lessons.record(agent, source, situation, correction)
    for agent, level in template.demo_autonomy.items():
        state.put(f"autonomy.{agent}", level)


def run_demo() -> dict[str, list[dict]]:
    return {slug: replay_workspace(slug, key) for slug, key in DEMO_WORKSPACES.items()}
