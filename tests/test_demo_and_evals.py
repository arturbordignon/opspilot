from opspilot.core import db
from opspilot.demo.replay import run_demo
from opspilot.evals import grade, load_cases


def test_offline_demo_runs_every_scenario():
    results = run_demo()
    assert [r["status"] for r in results] == ["completed", "completed", "completed", "completed", "closed"]
    assert db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE status = 'pending'")["n"] == 4
    assert db.query_one("SELECT COUNT(*) AS n FROM briefings")["n"] == 1


def test_eval_cases_are_well_formed():
    cases = load_cases()
    assert len({c["id"] for c in cases}) == len(cases)
    for case in cases:
        assert case["expect"]["route"] in {"support", "invoices", "leads", "other"}


def test_grader_passes_the_scripted_price_variance_run():
    variance = run_demo()[2]  # demo order: support, clean invoice, price variance, lead, other
    case = next(c for c in load_cases() if c["id"] == "invoice-price-variance")
    assert grade(case, variance) == []


def test_grader_reports_wrong_route():
    case = {"expect": {"route": "support"}}
    assert grade(case, {"route": "leads"}) == ["route: got 'leads', want 'support'"]
