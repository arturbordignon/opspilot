import dataclasses
import json
import time

import pytest
from conftest import submit_outcome

from opspilot.autonomy import missions, orchestrator
from opspilot.autonomy.autopilot import Autopilot, poll_mailbox, read_mail_file, recover
from opspilot.core import db, state
from opspilot.core.config import get_settings
from opspilot.core.llm import ScriptedLLM


def route_other():
    return ScriptedLLM([submit_outcome(route="other", confidence=0.9, language="en", reason="test")])


def test_state_defaults_and_validation():
    assert state.autopilot_enabled() and state.autonomy("support") == "assisted"
    state.set_autonomy("leads", "autonomous")
    assert state.snapshot()["autonomy"]["leads"] == "autonomous"
    with pytest.raises(ValueError):
        state.set_autonomy("router", "autonomous")


def test_mailbox_reads_eml_and_json(tmp_path):
    folder = get_settings().mailbox_dir
    folder.mkdir(parents=True)
    (folder / "a.eml").write_text("From: Dana <dana@example.com>\nSubject: Hello\n\nWhere is my order?\n")
    (folder / "b.json").write_text(json.dumps({"sender": "x@example.com", "subject": "Hi", "body": "Invoice"}))
    (folder / "notes.txt").write_text("ignored")
    assert poll_mailbox(folder) == 2
    rows = db.query("SELECT sender, subject, source FROM inbound ORDER BY id")
    assert rows[0] == {"sender": "dana@example.com", "subject": "Hello", "source": "mailbox"}
    assert sorted(p.name for p in (folder / "processed").iterdir()) == ["a.eml", "b.json"]
    assert read_mail_file(folder / "processed" / "a.eml")["body"].strip() == "Where is my order?"


def test_recover_requeues_interrupted_work():
    inbound_id = orchestrator.submit("a@example.com", "s", "b")
    db.execute("UPDATE inbound SET status = 'working' WHERE id = ?", (inbound_id,))
    assert recover() == 1
    assert db.query_one("SELECT status FROM inbound WHERE id = ?", (inbound_id,))["status"] == "retry"


def test_autopilot_works_the_queue_and_respects_pause():
    pilot = Autopilot(llm_factory=route_other, tick_s=0.05)
    state.set_autopilot(False)
    inbound_id = orchestrator.submit("a@example.com", "s", "b")
    pilot.tick()
    time.sleep(0.2)
    assert db.query_one("SELECT status FROM inbound WHERE id = ?", (inbound_id,))["status"] == "queued"
    state.set_autopilot(True)
    pilot.tick()
    for _ in range(50):
        if db.query_one("SELECT status FROM inbound WHERE id = ?", (inbound_id,))["status"] == "closed":
            break
        time.sleep(0.05)
    assert db.query_one("SELECT status FROM inbound WHERE id = ?", (inbound_id,))["status"] == "closed"
    pilot.stop()


def test_claimed_messages_are_left_alone():
    inbound_id = orchestrator.submit("a@example.com", "s", "b", status="claimed")
    pilot = Autopilot(llm_factory=route_other)
    pilot.tick()
    time.sleep(0.2)
    assert db.query_one("SELECT status FROM inbound WHERE id = ?", (inbound_id,))["status"] == "claimed"
    pilot.stop()


def test_model_missions_wait_one_interval_after_first_boot():
    due = missions.due()
    assert "payment_run" in due and "ops_briefing" not in due and "traffic_simulator" not in due


def test_payment_run_goes_through_policy_gates():
    db.execute("UPDATE invoices SET status = 'approved_for_payment' WHERE id = 1")
    result = missions.run("payment_run", route_other)
    assert "1 sent for sign-off" in result
    # Running again does not queue a second approval for the same invoice.
    assert missions.run("payment_run", route_other) == "nothing to pay"


def test_payment_run_pays_directly_when_autonomous():
    db.execute("UPDATE invoices SET status = 'approved_for_payment' WHERE id = 1")
    state.set_autonomy("invoices", "autonomous")
    assert "1 payment(s) scheduled" in missions.run("payment_run", route_other)
    assert db.query_one("SELECT status FROM payments")["status"] == "scheduled"


def test_briefing_mission_stores_the_memo():
    briefing = ScriptedLLM([submit_outcome(headline="All quiet", highlights=["a"], risks=[], recommendations=[],
                                           summary="Nothing happened.")])
    assert missions.run("ops_briefing", lambda: briefing) == "All quiet"
    assert db.query_one("SELECT headline FROM briefings")["headline"] == "All quiet"


def test_broken_mission_is_recorded_not_raised(monkeypatch):
    def boom(_llm):
        raise RuntimeError("kaput")

    broken = dataclasses.replace(missions.MISSIONS["payment_run"], fn=boom)
    monkeypatch.setitem(missions.MISSIONS, "payment_run", broken)
    assert missions.run("payment_run") == "error: kaput"
    assert db.query_one("SELECT last_status FROM missions WHERE name = 'payment_run'")["last_status"] == "error"
