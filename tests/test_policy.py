import pytest
from conftest import SUPPORT_OUTCOME, submit_outcome
from pydantic import ValidationError

from opspilot.agents import AGENTS
from opspilot.core import db, events, policy, simulator
from opspilot.core.llm import ScriptedLLM
from opspilot.core.policy import Limits, Policy
from opspilot.core.runtime import run_agent


def test_template_policy_is_published():
    assert policy.active().limits.refund_assisted == 50
    assert policy.active().owners.tier_a == "jordan.lee"
    assert len(policy.versions()) == 1


def test_limits_must_be_ordered():
    with pytest.raises(ValidationError):
        Limits(refund_assisted=300, refund_autonomous=100)


def test_draft_publish_diff_and_rollback():
    body = policy.active().model_copy(deep=True)
    body.limits.refund_assisted = 80
    body.rules["support"].append("Always offer a replacement before a refund.")
    policy.save_draft(body, "ops.lead", "Raise limit")
    changes = policy.diff(policy.active().model_dump(), policy.draft()["body"])
    assert {"field": "limits.refund_assisted", "before": 50.0, "after": 80.0} in changes
    published = policy.publish("ops.lead")
    assert policy.active().limits.refund_assisted == 80 and policy.draft() is None
    assert any("published" in e["message"] for e in events.since(0))
    policy.rollback(1, "ops.lead")
    assert policy.active().limits.refund_assisted == 50
    assert [v["status"] for v in policy.versions()][:2] == ["published", "archived"]
    assert published["id"] == 2


def test_publish_without_draft_fails():
    with pytest.raises(ValueError, match="no draft"):
        policy.publish("ops.lead")


def test_published_limits_drive_the_gate():
    raised = policy.active().model_copy(deep=True)
    raised.limits.refund_assisted = 200
    raised.limits.refund_autonomous = 300
    policy.publish("ops.lead", body=raised)
    llm = ScriptedLLM([{"tools": [("issue_refund", {"order_id": "O-1003", "amount": 149, "reason": "x"})]},
                       submit_outcome(**SUPPORT_OUTCOME)])
    run_agent(AGENTS["support"], "hi", llm)
    assert db.query_one("SELECT status FROM refunds")["status"] == "issued"


def test_house_rules_owners_and_profile_reach_the_prompt():
    prompt = AGENTS["leads"].system_prompt(policy.active())
    assert "Brightline Home Goods" in prompt
    assert "House rules set by Brightline Home Goods" in prompt
    assert "Trade terms: 15-25% off list price" in prompt
    assert "'jordan.lee' for A" in prompt
    assert prompt.rstrip().endswith(".")  # the date line comes last, for prompt caching


def test_simulator_shows_what_a_change_would_have_done():
    llm = ScriptedLLM([{"tools": [("issue_refund", {"order_id": "O-1003", "amount": 149, "reason": "x"})]},
                       submit_outcome(**SUPPORT_OUTCOME)])
    run_agent(AGENTS["support"], "hi", llm)
    looser = Policy.model_validate(policy.active().model_dump())
    looser.limits.refund_assisted = 200
    looser.limits.refund_autonomous = 300
    result = simulator.simulate(looser)
    assert result["actions"] == 1 and result["changed"] == 1
    assert result["examples"][0]["before"] == "held" and result["examples"][0]["after"] == "auto"
    assert result["money_without_review"] == {"before": 0.0, "after": 149.0}
    shadow = simulator.simulate(policy.active(), {"support": "shadow"})
    assert shadow["agents"]["support"]["after"] == {"recorded": 1}
