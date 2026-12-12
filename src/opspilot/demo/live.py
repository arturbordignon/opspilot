"""Public demo mode: the whole product runs on its own, with no API key and no model calls.

Turn it on with `OPSPILOT_DEMO=1` (or `opspilot serve --demo`). Then:

- every model decision comes from the demo clients' scripts (`DemoLLM`), paced so a visitor
  can watch the steps arrive; tools, policy gates, approvals, ledger and traces are all real;
- a driver feeds each demo client its scripted messages one at a time, as if customers and
  vendors were writing in, and resets the client when it has seen them all;
- a message nobody scripted is closed with an explanation, so a visitor can type anything.

Scripts were written against freshly seeded data. `DemoLLM` remaps the record ids they mention
(ticket, invoice, lead) to the ids the real tools returned, so cases can run in any order.
"""

from __future__ import annotations

import html
import json
import os
import re
import time
from typing import Any

from opspilot.core import db, state, workspace
from opspilot.core.llm import ScriptedLLM

NOT_SCRIPTED = ("Not worked in the demo: no model is connected, so only the example messages run. "
                "Start OpsPilot with your own Claude key to try any message.")
# Scripted cases already finished when a demo client resets; the rest arrive live.
PRELOADED = 2
REMAPPED_BY_TOOL = {"record_invoice": "invoice_id", "upsert_lead": "lead_id"}
TICKET = re.compile(r"Ticket #(\d+) was opened")


def enabled() -> bool:
    return os.environ.get("OPSPILOT_DEMO", "").lower() not in ("", "0", "false", "no")


def _seconds(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def _template():
    from opspilot.demo.templates import TEMPLATES

    return TEMPLATES.get(workspace.profile().template)


def scripted_cases(template) -> list[dict]:
    """The template's scenarios that have scripts, in script order."""
    cases = {c["id"]: c for c in template.scenarios()}
    return [cases[key] for key in template.scripts if key in cases]


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") or str(b.get("content", "")) for b in content if isinstance(b, dict))


class DemoLLM(ScriptedLLM):
    """Plays the script that matches the message, one paced turn at a time."""

    def __init__(self, pace: float | None = None):
        super().__init__(turns=[], model="demo-scripted")
        self.pace = _seconds("OPSPILOT_DEMO_PACE", 1.2) if pace is None else pace
        self.chosen = False

    def _choose(self, first_message: str) -> list[dict]:
        template = _template()
        for case in scripted_cases(template) if template else []:
            if f'subject="{html.escape(case["subject"])}"' in first_message:
                return [json.loads(json.dumps(t)) for t in template.scripts[case["id"]]]
        return [{"tools": [("submit_outcome", {"route": "other", "confidence": 1.0, "language": "en",
                                               "reason": NOT_SCRIPTED})]}]

    def complete(self, system, messages, tools):
        if not self.chosen:
            self.turns, self.chosen = self._choose(_text(messages[0]["content"])), True
        if self.turns:
            self.turns[0] = remap(self.turns[0], actual_ids(messages))
        if self.pace:
            time.sleep(self.pace)
        return super().complete(system, messages, tools)


def actual_ids(messages: list[dict]) -> dict[str, int]:
    """Record ids this run has really seen: the ticket opened for it, invoices and leads it wrote."""
    ids: dict[str, int] = {}
    match = TICKET.search(_text(messages[0]["content"]))
    if match:
        ids["ticket_id"] = int(match.group(1))
    names: dict[str, str] = {}
    for message in messages:
        if isinstance(message["content"], str):
            continue
        for block in message["content"]:
            if block.get("type") == "tool_use":
                names[block["id"]] = block["name"]
            elif block.get("type") == "tool_result" and names.get(block["tool_use_id"]) in REMAPPED_BY_TOOL:
                key = REMAPPED_BY_TOOL[names[block["tool_use_id"]]]
                try:
                    ids[key] = int(json.loads(block["content"])[key])
                except (ValueError, KeyError, TypeError):
                    pass
    return ids


def remap(turn: dict, ids: dict[str, int]) -> dict:
    def fix(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: ids[k] if k in ids and isinstance(v, int) else fix(v) for k, v in value.items()}
        if isinstance(value, list):
            return [fix(v) for v in value]
        return value

    if "tools" in turn:
        turn = {**turn, "tools": [(name, fix(args)) for name, args in turn["tools"]]}
    return turn


# ---- the driver --------------------------------------------------------------------------------
LIVE = ("queued", "claimed", "routing", "working", "retry")


def reset(slug: str) -> None:
    """Start a demo client over: fresh data, a month of history, the first cases already done."""
    from opspilot.demo.replay import replay_workspace

    replay_workspace(slug, workspace.profile(slug).template, upto=PRELOADED)
    with workspace.use(slug):
        state.put("demo.last_sent", time.time())
        state.put("autopilot", True)


def tick() -> str | None:
    """Called by the autopilot for each demo client when it has nothing in flight."""
    template = _template()
    if not template or not template.scripts:
        return None
    if db.query_one(f"SELECT COUNT(*) AS n FROM inbound WHERE status IN ({','.join('?' * len(LIVE))})", LIVE)["n"]:
        return None
    now, last = time.time(), state.get("demo.last_sent") or 0
    seen = {row["subject"] for row in db.query("SELECT subject FROM inbound")}
    waiting = [c for c in scripted_cases(template) if c["subject"] not in seen]
    if waiting and now - last >= _seconds("OPSPILOT_DEMO_GAP", 25):
        from opspilot.autonomy.orchestrator import submit

        case = waiting[0]
        submit(case["sender"], case["subject"], case["body"], source="simulator")
        state.put("demo.last_sent", now)
        return f"sent {case['id']}"
    if not waiting and now - last >= _seconds("OPSPILOT_DEMO_HOLD", 180):
        reset(workspace.current())
        return "reset"
    return None
