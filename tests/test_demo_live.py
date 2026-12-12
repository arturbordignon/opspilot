import pytest

from opspilot.autonomy import missions, orchestrator
from opspilot.core import db, narrate, workspace
from opspilot.core.llm import default_llm
from opspilot.demo import live
from opspilot.demo.templates import TEMPLATES


@pytest.fixture
def demo(monkeypatch):
    for name, value in {"OPSPILOT_DEMO": "1", "OPSPILOT_DEMO_PACE": "0", "OPSPILOT_DEMO_GAP": "0",
                        "OPSPILOT_DEMO_HOLD": "0"}.items():
        monkeypatch.setenv(name, value)
    live.reset("brightline")


def work_queue() -> list[dict]:
    rows = db.query("SELECT id FROM inbound WHERE status = 'queued' ORDER BY id")
    return [orchestrator.process(r["id"], live.DemoLLM()) for r in rows]


def errors() -> list[str]:
    return [s["text"] for c in narrate.cases(50) for s in c["steps"] if s["state"] == "error"]


def test_the_loop_plays_every_script_cleanly_then_resets(demo):
    scripted = live.scripted_cases(TEMPLATES["brightline"])
    assert db.query_one("SELECT COUNT(*) AS n FROM inbound")["n"] == live.PRELOADED
    sent = []
    while (result := live.tick()) and result.startswith("sent"):
        sent.append(result)
        assert all(r["status"] in ("completed", "closed") for r in work_queue())
    assert len(sent) == len(scripted) - live.PRELOADED
    assert errors() == []
    assert result == "reset"
    assert db.query_one("SELECT COUNT(*) AS n FROM inbound")["n"] == live.PRELOADED


def test_record_ids_follow_the_real_records_in_any_order(demo):
    # The lead and the second invoice arrive before the scripts expect them to.
    cases = {c["id"]: c for c in TEMPLATES["brightline"].scenarios()}
    db.execute("INSERT INTO tickets (customer_email, subject, body) VALUES ('x@example.com', 'filler', 'filler')")
    for key in ("lead-hotel", "invoice-price-variance"):
        c = cases[key]
        orchestrator.submit(c["sender"], c["subject"], c["body"])
    assert [r["status"] for r in work_queue()] == ["completed", "completed"]
    assert errors() == []


def test_unscripted_messages_are_closed_with_an_explanation(demo):
    orchestrator.submit("someone@example.com", "Hello", "Can you do my taxes?")
    [result] = work_queue()
    assert result["status"] == "closed"
    assert "no model is connected" in narrate.cases(1)[0]["steps"][0]["text"]


def test_demo_never_reaches_a_model(demo):
    assert isinstance(default_llm(), live.DemoLLM)
    with workspace.use("brightline"):
        assert not any(missions.MISSIONS[name].uses_model for name in missions.due())


def test_remap_only_touches_known_integer_ids():
    turn = {"tools": [("update_ticket", {"ticket_id": 1, "status": "open", "nested": {"invoice_id": 2}})]}
    out = live.remap(turn, {"ticket_id": 7, "invoice_id": 9})
    assert out["tools"][0][1] == {"ticket_id": 7, "status": "open", "nested": {"invoice_id": 9}}


def test_the_lumen_loop_runs_cleanly_too(demo):
    from opspilot.demo.templates import create_workspace

    create_workspace("lumen", "lumen")
    live.reset("lumen")
    with workspace.use("lumen"):
        while (result := live.tick()) and result.startswith("sent"):
            assert all(r["status"] in ("completed", "closed") for r in work_queue())
        assert errors() == []
        assert result == "reset"


def test_the_public_demo_api_is_guarded(demo, monkeypatch):
    from fastapi.testclient import TestClient

    from opspilot.api.app import app

    monkeypatch.setenv("OPSPILOT_AUTOPILOT", "0")
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["demo"] is True and health["model"] == "demo-scripted"
        refused = client.post("/api/workspaces", json={"slug": "acme", "name": "Acme", "template": "blank"})
        assert refused.status_code == 403
        too_long = client.post("/api/inbound", json={"sender": "a@example.com", "subject": "x", "body": "x" * 20_001})
        assert too_long.status_code == 422
