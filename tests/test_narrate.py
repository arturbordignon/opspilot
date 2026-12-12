from conftest import SUPPORT_OUTCOME, submit_outcome

from opspilot.agents import AGENTS
from opspilot.autonomy import orchestrator
from opspilot.core import narrate, state
from opspilot.core.llm import ScriptedLLM
from opspilot.core.runtime import run_agent
from opspilot.demo.brightline import SCRIPTS


def test_steps_read_as_sentences():
    llm = ScriptedLLM([
        {"text": "Checking the customer first.", "tools": [("lookup_customer", {"email": "maya.chen@example.com"})]},
        {"tools": [("issue_refund", {"order_id": "O-1003", "amount": 149, "reason": "damaged"})]},
        submit_outcome(**SUPPORT_OUTCOME),
    ])
    result = run_agent(AGENTS["support"], "hi", llm)
    steps = narrate.narrate_run(result.run_id)
    assert steps[0] == {"state": "thought", "text": "Checking the customer first."}
    assert steps[1] == {"state": "done", "text": "Found Maya Chen with 2 orders"}
    assert steps[2] == {"state": "held", "text": "Refund of $149.00 on O-1003 is waiting for you"}


def test_shadow_writes_are_narrated_as_would_have():
    state.set_autonomy("support", "shadow")
    llm = ScriptedLLM([{"tools": [("cancel_order", {"order_id": "O-1006"})]}, submit_outcome(**SUPPORT_OUTCOME)])
    result = run_agent(AGENTS["support"], "hi", llm)
    assert narrate.narrate_run(result.run_id) == [{"state": "recorded", "text": "Would have: cancelled order O-1006"}]


def test_errors_are_explained():
    llm = ScriptedLLM([{"tools": [("cancel_order", {"order_id": "O-1002"})]}, submit_outcome(**SUPPORT_OUTCOME)])
    step = narrate.narrate_run(run_agent(AGENTS["support"], "hi", llm).run_id)[0]
    assert step["state"] == "error" and "shipped" in step["text"]


def test_cases_include_routing_and_pending():
    inbound_id = orchestrator.submit("sofia.r@example.com", "Plates arrived broken", "O-1003 broken")
    orchestrator.process(inbound_id, ScriptedLLM([dict(t) for t in SCRIPTS["support-damaged-small"]]))
    case = narrate.cases()[0]
    assert case["agent"] == "support" and case["pending"] == 1
    assert case["steps"][0]["text"].startswith("Routed to Support:")
    assert any(s["state"] == "held" for s in case["steps"])
    assert narrate.agent_status("support") == {"state": "waiting", "text": "Waiting for you on 1 decision"}


def test_missing_credentials_become_a_next_step():
    raw = '"Could not resolve authentication method. Expected one of api_key, auth_token"'
    assert "ant auth login" in narrate.explain_error(raw)
    assert narrate.explain_error(None) is None
