from fastapi.testclient import TestClient

from opspilot.api.app import app
from opspilot.autonomy import autopilot
from opspilot.core import db, ledger, state, workspace
from opspilot.demo.replay import run_demo


def test_classification_rules():
    assert ledger.classify("support", {"resolution": "resolved"}, 0, 0) == "ticket_resolved"
    assert ledger.classify("support", {"resolution": "resolved"}, 1, 0) == "ticket_assisted"
    assert ledger.classify("invoices", {"decision": "duplicate"}, 0, 0) == "duplicate_blocked"
    assert ledger.classify("invoices", {"decision": "on_hold"}, 0, 1) == "invoice_exception"
    assert ledger.classify("leads", {"tier": "B"}, 0, 0) == "lead_qualified"
    assert ledger.classify("leads", {"tier": "disqualified"}, 0, 0) == "lead_screened"
    assert ledger.classify("analyst", {}, 0, 0) is None


def test_demo_month_is_priced_and_valued():
    run_demo()
    with workspace.use("brightline"):
        s = ledger.summary()
        kinds = {line["kind"]: line["count"] for line in s["lines"]}
        assert kinds == {"ticket_assisted": 1, "invoice_processed": 1, "invoice_exception": 1, "lead_qualified": 1}
        assert s["billed_usd"] == 0.45 + 1.50 + 3.00 + 6.00
        assert s["money_protected_usd"] == 240.0  # 60 sets billed $4 over the PO price
        assert s["pipeline_usd"] == 25000.0
        assert s["roi"] and s["roi"] > 1
        statement = ledger.statement_markdown()
        assert "Invoice exception caught" in statement and "$10.95" in statement
        assert ledger.statement_csv().splitlines()[0].startswith("client,month,outcome")


def test_outcomes_are_recorded_once_per_run():
    run_demo()
    with workspace.use("lumen"):
        run_id = db.query_one("SELECT run_id FROM outcomes LIMIT 1")["run_id"]
        ledger.record(run_id)
        assert db.query_one("SELECT COUNT(*) AS n FROM outcomes WHERE run_id = ?", (run_id,))["n"] == 1


def test_budget_guard_pauses_the_client():
    db.execute("INSERT INTO runs (agent, status, cost_usd) VALUES ('support', 'completed', 30)")
    assert autopilot.budget_guard() is True
    assert state.autopilot_enabled() is False


def test_agency_rollup_covers_every_client():
    run_demo()
    with TestClient(app) as c:
        data = c.get("/api/agency").json()
        assert {r["slug"] for r in data["clients"]} == {"brightline", "lumen"}
        assert data["totals"]["outcomes"] == 7
        assert data["totals"]["billed_usd"] == round(10.95 + 8.40, 2)
        assert "Lumen Coffee Roasters" in c.get("/api/statement", headers={"X-Workspace": "lumen"}).text
