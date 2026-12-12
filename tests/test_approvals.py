import pytest

from opspilot.core import approvals, db, events
from opspilot.core.tools import ToolError


def _request_refund(amount=149):
    return approvals.request(None, "support", "issue_refund",
                             {"order_id": "O-1003", "amount": amount, "reason": "damaged"}, "over limit")


def test_approve_runs_the_exact_action():
    approval_id = _request_refund()
    result = approvals.approve(approval_id, "ops.lead")
    assert result["status"] == "executed"
    assert db.query_one("SELECT amount, status FROM refunds") == {"amount": 149.0, "status": "issued"}
    assert any("approved issue_refund" in e["message"] for e in events.since(0))


def test_approval_rechecks_rules_at_decision_time():
    first, second = _request_refund(149), _request_refund(149)
    approvals.approve(first, "ops.lead")
    result = approvals.approve(second, "ops.lead")
    assert result["status"] == "failed" and "exceeds" in result["result"]["error"]


def test_reject_never_runs():
    approval_id = _request_refund()
    approvals.reject(approval_id, "ops.lead", "photo missing")
    assert db.query_one("SELECT COUNT(*) AS n FROM refunds")["n"] == 0


def test_cannot_decide_twice():
    approval_id = _request_refund()
    approvals.reject(approval_id, "ops.lead")
    with pytest.raises(ToolError, match="already rejected"):
        approvals.approve(approval_id, "ops.lead")
