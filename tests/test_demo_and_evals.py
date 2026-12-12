from opspilot.core import db, workspace
from opspilot.demo.replay import run_demo
from opspilot.evals import grade, load_cases


def test_offline_demo_runs_every_scenario_for_every_client():
    results = run_demo()
    assert [r["status"] for r in results["brightline"]] == ["completed"] * 4 + ["closed"]
    assert [r["status"] for r in results["lumen"]] == ["completed"] * 3 + ["closed"]
    with workspace.use("brightline"):
        assert db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE status = 'pending'")["n"] == 4
        assert db.query_one("SELECT COUNT(*) AS n FROM briefings")["n"] == 1
    with workspace.use("lumen"):
        # Lumen's $22 refund is under its $30 limit, so it ran with nobody involved.
        assert db.query_one("SELECT status FROM refunds")["status"] == "issued"


def test_eval_cases_are_well_formed():
    cases = load_cases()
    assert len({c["id"] for c in cases}) == len(cases)
    for case in cases:
        assert case["expect"]["route"] in {"support", "invoices", "leads", "other"}


def test_grader_passes_the_scripted_price_variance_run():
    variance = run_demo()["brightline"][2]  # order: support, clean invoice, price variance, lead, other
    case = next(c for c in load_cases() if c["id"] == "invoice-price-variance")
    assert grade(case, variance) == []


def test_grader_reports_wrong_route():
    case = {"expect": {"route": "support"}}
    assert grade(case, {"route": "leads"}) == ["route: got 'leads', want 'support'"]
