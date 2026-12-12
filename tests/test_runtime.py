from conftest import SUPPORT_OUTCOME, submit_outcome

from opspilot.agents import AGENTS
from opspilot.core import db, state
from opspilot.core.config import Settings
from opspilot.core.llm import ScriptedLLM
from opspilot.core.runtime import run_agent

SUPPORT = AGENTS["support"]


def steps(run_id):
    return [(s["kind"], s["name"], s["is_error"]) for s in db.query("SELECT * FROM steps WHERE run_id = ?", (run_id,))]


def test_completes_with_typed_outcome():
    result = run_agent(SUPPORT, "hi", ScriptedLLM([submit_outcome(**SUPPORT_OUTCOME)]))
    assert result.status == "completed" and result.outcome["resolution"] == "resolved"
    assert db.query_one("SELECT status FROM runs WHERE id = ?", (result.run_id,))["status"] == "completed"


def test_risky_action_is_held_not_executed():
    llm = ScriptedLLM([
        {"tools": [("issue_refund", {"order_id": "O-1003", "amount": 149, "reason": "damaged"})]},
        submit_outcome(**SUPPORT_OUTCOME),
    ])
    result = run_agent(SUPPORT, "hi", llm)
    assert ("approval", "issue_refund", 0) in steps(result.run_id)
    assert db.query_one("SELECT COUNT(*) AS n FROM refunds")["n"] == 0
    assert db.query_one("SELECT status FROM approvals")["status"] == "pending"
    # The model was told plainly that nothing happened yet.
    tool_result = llm.calls[1][-1]["content"][0]["content"]
    assert "pending_approval" in tool_result and "NOT executed" in tool_result


def test_shadow_mode_simulates_writes_but_runs_reads():
    state.set_autonomy("support", "shadow")
    llm = ScriptedLLM([
        {"tools": [("lookup_customer", {"email": "maya.chen@example.com"}),
                   ("cancel_order", {"order_id": "O-1006"})]},
        submit_outcome(**SUPPORT_OUTCOME),
    ])
    result = run_agent(SUPPORT, "hi", llm)
    assert ("tool", "lookup_customer", 0) in steps(result.run_id)
    assert ("simulated", "cancel_order", 0) in steps(result.run_id)
    assert db.query_one("SELECT status FROM orders WHERE id = 'O-1006'")["status"] == "processing"


def test_tool_outside_allow_list_is_refused():
    llm = ScriptedLLM([{"tools": [("schedule_payment", {"invoice_id": 1})]}, submit_outcome(**SUPPORT_OUTCOME)])
    result = run_agent(SUPPORT, "hi", llm)
    assert ("tool", "schedule_payment", 1) in steps(result.run_id)
    assert db.query_one("SELECT COUNT(*) AS n FROM payments")["n"] == 0


def test_invalid_arguments_go_back_to_the_model():
    llm = ScriptedLLM([{"tools": [("issue_refund", {"order_id": "O-1003", "amount": -5, "reason": "x"})]},
                       submit_outcome(**SUPPORT_OUTCOME)])
    result = run_agent(SUPPORT, "hi", llm)
    assert result.status == "completed"
    assert ("tool", "issue_refund", 1) in steps(result.run_id)


def test_invalid_outcome_can_be_corrected():
    llm = ScriptedLLM([submit_outcome(ticket_id=1, category="nonsense"), submit_outcome(**SUPPORT_OUTCOME)])
    assert run_agent(SUPPORT, "hi", llm).status == "completed"


def test_nudges_once_then_fails_without_outcome():
    llm = ScriptedLLM([{"text": "All done!"}, {"text": "Really done."}])
    result = run_agent(SUPPORT, "hi", llm)
    assert result.status == "failed" and "submit_outcome" in result.error
    assert "submit_outcome" in llm.calls[1][-1]["content"]


def test_step_budget_is_enforced():
    looping = [{"tools": [("search_kb", {"query": "refund"})]} for _ in range(5)]
    result = run_agent(SUPPORT, "hi", ScriptedLLM(looping), settings=Settings(max_steps=3))
    assert result.status == "failed" and "Step budget" in result.error


def test_refusal_stops_the_run():
    result = run_agent(SUPPORT, "hi", ScriptedLLM([{"text": "", "stop_reason": "refusal"}]))
    assert result.status == "refused"


def test_parallel_tool_results_return_in_one_message():
    llm = ScriptedLLM([
        {"tools": [("lookup_customer", {"email": "maya.chen@example.com"}), ("search_kb", {"query": "cancel"})]},
        submit_outcome(**SUPPORT_OUTCOME),
    ])
    run_agent(SUPPORT, "hi", llm)
    results = llm.calls[1][-1]["content"]
    assert [b["type"] for b in results] == ["tool_result", "tool_result"]
