"""Offline demo: replay scripted agent turns so the product can be explored without an API key.

The tools, policy gate, approval queue, ledger, database writes and traces are all real; only
the model's decisions are scripted. Each demo client is reset and replayed in its own
workspace.
"""

from __future__ import annotations

from opspilot.autonomy import missions, orchestrator
from opspilot.core import workspace
from opspilot.core.llm import ScriptedLLM
from opspilot.demo.templates import DEMO_WORKSPACES, TEMPLATES, create_workspace


def replay_workspace(slug: str, template_key: str) -> list[dict]:
    template = TEMPLATES[template_key]
    create_workspace(slug, template_key, reset=True)
    cases = {c["id"]: c for c in template.scenarios()}
    results = []
    with workspace.use(slug):
        # Record ids in the scripts assume this order on freshly seeded data.
        for case_id, turns in template.scripts.items():
            case = cases[case_id]
            inbound_id = orchestrator.submit(case["sender"], case["subject"], case["body"])
            results.append(orchestrator.process(inbound_id, ScriptedLLM([dict(t) for t in turns])))
        if template.briefing:
            missions.run("ops_briefing", lambda: ScriptedLLM([dict(t) for t in template.briefing]))
    return results


def run_demo() -> dict[str, list[dict]]:
    return {slug: replay_workspace(slug, key) for slug, key in DEMO_WORKSPACES.items()}
