import pytest
from conftest import SUPPORT_OUTCOME, submit_outcome

from opspilot.agents import AGENTS
from opspilot.core import approvals, db, lessons, policy, state, trust
from opspilot.core.llm import ScriptedLLM
from opspilot.core.runtime import run_agent
from opspilot.core.tools import ToolError

REFUND = {"order_id": "O-1003", "amount": 149, "reason": "damaged"}
EMAIL = {"to": "vendor@example.com", "subject": "s", "body": "b", "related": ""}


def test_edit_before_approve_runs_the_edit_and_teaches_the_agent():
    approval_id = approvals.request(None, "support", "issue_refund", REFUND, "over limit")
    result = approvals.approve(approval_id, "ops.lead", "Only two plates broke", {**REFUND, "amount": 60})
    assert result["edited"] and result["status"] == "executed"
    assert db.query_one("SELECT amount FROM refunds")["amount"] == 60
    row = approvals.list_approvals("executed")[0]
    assert row["original_args"]["amount"] == 149 and row["args"]["amount"] == 60
    lesson = lessons.list_all()[0]
    assert lesson["source"] == "edit" and "149" in lesson["correction"] and "Only two plates" in lesson["correction"]
    assert "Only two plates broke" in AGENTS["support"].system_prompt(policy.active())


def test_invalid_edit_is_refused():
    approval_id = approvals.request(None, "support", "issue_refund", REFUND, "over limit")
    with pytest.raises(ToolError, match="invalid"):
        approvals.approve(approval_id, "ops.lead", "", {**REFUND, "amount": -5})


def test_rejection_note_becomes_a_lesson_and_an_eval_draft():
    approval_id = approvals.request(None, "invoices", "send_email", EMAIL, "external")
    approvals.reject(approval_id, "ops.lead", "We never email this vendor; call them.")
    lesson = lessons.list_all()[0]
    assert lesson["source"] == "rejection" and lesson["agent"] == "invoices"
    case = lessons.to_eval_case(lesson["id"])
    assert case["expect"] == {"route": "invoices", "must_not_call": ["send_email"]}


def test_inactive_lessons_leave_the_prompt():
    lesson_id = lessons.add_manual("leads", "Hotel groups always get a call, not an email.", "ops.lead")
    assert "Hotel groups always" in AGENTS["leads"].system_prompt(policy.active())
    lessons.set_active(lesson_id, False)
    assert "Hotel groups always" not in AGENTS["leads"].system_prompt(policy.active())


def test_shadow_mode_creates_calibration_reviews_that_never_execute():
    state.set_autonomy("support", "shadow")
    llm = ScriptedLLM([{"tools": [("cancel_order", {"order_id": "O-1006"})]}, submit_outcome(**SUPPORT_OUTCOME)])
    run_agent(AGENTS["support"], "hi", llm)
    review = approvals.list_approvals("pending", "shadow")[0]
    with pytest.raises(ToolError, match="shadow review"):
        approvals.approve(review["id"], "ops.lead")
    approvals.review_shadow(review["id"], "ops.lead", agree=True)
    assert db.query_one("SELECT status FROM orders WHERE id = 'O-1006'")["status"] == "processing"
    assert approvals.list_approvals("agreed")[0]["id"] == review["id"]


def test_circuit_breaker_demotes_after_repeated_corrections():
    state.set_autonomy("invoices", "autonomous")
    for _ in range(3):
        approvals.reject(approvals.request(None, "invoices", "send_email", EMAIL, "x"), "ops.lead")
    assert state.autonomy("invoices") == "assisted"
    assert trust.agent_trust("invoices")["breaker"]["from"] == "autonomous"


def test_breaker_never_fires_on_a_good_record():
    state.set_autonomy("support", "autonomous")
    for _ in range(5):
        approvals.approve(approvals.request(None, "support", "issue_refund", {**REFUND, "amount": 1}, "x"), "ops.lead")
    assert state.autonomy("support") == "autonomous"


def test_trust_recommends_promotion_only_with_enough_evidence():
    state.set_autonomy("leads", "shadow")
    assert trust.agent_trust("leads")["recommendation"] is None
    for _ in range(10):
        review_id = approvals.request(None, "leads", "send_email", EMAIL, "shadow", mode="shadow")
        approvals.review_shadow(review_id, "ops.lead", agree=True)
    t = trust.agent_trust("leads")
    assert t["reviewed"] == 10 and t["acceptance"] == 1.0 and t["recommendation"] == "assisted"


def test_trust_recommends_demotion_when_people_disagree_too_often():
    # Spread out enough not to trip the breaker, but acceptance falls below 80%.
    for agree in (False, False, True, True, True, True, True):
        review_id = approvals.request(None, "support", "issue_refund", REFUND, "x", mode="shadow")
        approvals.review_shadow(review_id, "ops.lead", agree=agree)
    t = trust.agent_trust("support")
    assert state.autonomy("support") == "assisted"
    assert t["recommendation"] == "shadow" and t["acceptance"] == pytest.approx(5 / 7)


def test_three_quick_disagreements_trip_the_breaker_instead():
    for agree in (True, False, False, True, False):
        review_id = approvals.request(None, "support", "issue_refund", REFUND, "x", mode="shadow")
        approvals.review_shadow(review_id, "ops.lead", agree=agree)
    assert state.autonomy("support") == "shadow"
