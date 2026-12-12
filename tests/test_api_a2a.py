import pytest
from conftest import SUPPORT_OUTCOME, submit_outcome
from fastapi.testclient import TestClient

from opspilot.api.app import app
from opspilot.autonomy import orchestrator
from opspilot.core import db
from opspilot.core.llm import ScriptedLLM
from opspilot.demo.brightline import SCRIPTS

A2A = {"A2A-Version": "1.0"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(orchestrator, "default_llm",
                        lambda: ScriptedLLM([dict(t) for t in SCRIPTS["support-damaged-small"]]))
    with TestClient(app) as c:
        yield c


def rpc(client, method, params, headers=A2A):
    return client.post("/a2a", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                       headers=headers).json()


def message(text="My dinnerware O-1003 arrived broken"):
    return {"messageId": "m1", "role": "ROLE_USER", "parts": [{"text": text}],
            "metadata": {"sender": "sofia.r@example.com"}}


# --- dashboard API ---------------------------------------------------------------------
def test_health_and_state(client):
    assert client.get("/api/health").json()["ok"]
    assert client.get("/api/state").json()["autonomy"]["support"] == "assisted"


def test_inbound_is_queued_for_the_autopilot(client):
    r = client.post("/api/inbound", json={"sender": "a@example.com", "subject": "s", "body": "b"})
    assert r.status_code == 202
    assert client.get("/api/inbound").json()[0]["status"] == "queued"


def test_autonomy_endpoint_validates(client):
    assert client.put("/api/autonomy/support", json={"level": "shadow"}).json()["autonomy"]["support"] == "shadow"
    assert client.put("/api/autonomy/support", json={"level": "yolo"}).status_code == 422


def test_approval_endpoints(client):
    inbound_id = orchestrator.submit("sofia.r@example.com", "Broken", "O-1003 broken")
    orchestrator.process(inbound_id)
    pending = client.get("/api/approvals?status=pending").json()
    assert pending[0]["tool"] == "issue_refund"
    assert client.post(f"/api/approvals/{pending[0]['id']}/approve", json={}).json()["status"] == "executed"
    assert client.post(f"/api/approvals/{pending[0]['id']}/approve", json={}).status_code == 409


def test_records_are_allow_listed(client):
    assert client.get("/api/records/tickets").status_code == 200
    assert client.get("/api/records/sqlite_master").status_code == 404


def test_missions_listing(client):
    names = {m["name"] for m in client.get("/api/missions").json()}
    assert {"sla_watchdog", "payment_run", "lead_followup", "ops_briefing"} <= names


# --- A2A v1.0 ----------------------------------------------------------------------------
def test_agent_card(client):
    card = client.get("/.well-known/agent-card.json").json()
    assert card["supportedInterfaces"][0] == {
        "url": "http://testserver/a2a", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
    assert {s["id"] for s in card["skills"]} >= {"customer-support", "accounts-payable"}
    for key in ("name", "description", "version", "capabilities", "defaultInputModes", "defaultOutputModes"):
        assert key in card


def test_send_message_runs_the_pipeline(client):
    reply = rpc(client, "SendMessage", {"message": message()})
    task = reply["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_COMPLETED"
    assert task["metadata"]["pendingApprovals"] == 1
    assert task["artifacts"][0]["parts"][1]["data"]["category"] == "damaged_item"
    got = rpc(client, "GetTask", {"id": task["id"], "historyLength": 0})["result"]
    assert got["id"] == task["id"] and "history" not in got


def test_return_immediately_then_cancel(client):
    params = {"message": message(), "configuration": {"returnImmediately": True}}
    task = rpc(client, "SendMessage", params)["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_SUBMITTED"
    assert rpc(client, "CancelTask", {"id": task["id"]})["result"]["status"]["state"] == "TASK_STATE_CANCELED"


def test_finished_task_cannot_be_canceled(client):
    task = rpc(client, "SendMessage", {"message": message()})["result"]["task"]
    assert rpc(client, "CancelTask", {"id": task["id"]})["error"]["code"] == -32002


@pytest.mark.parametrize("method,params,code", [
    ("GetTask", {"id": "missing"}, -32001),
    ("SendStreamingMessage", {}, -32004),
    ("NoSuchMethod", {}, -32601),
    ("SendMessage", {"message": {"messageId": "x", "role": "ROLE_USER", "parts": []}}, -32602),
])
def test_errors(client, method, params, code):
    error = rpc(client, method, params)["error"]
    assert error["code"] == code
    if code == -32001:
        assert error["data"][0]["reason"] == "TASK_NOT_FOUND"


def test_version_header_is_required(client):
    assert rpc(client, "GetTask", {"id": "x"}, headers={})["error"]["code"] == -32009


def test_out_of_scope_task_is_rejected(client, monkeypatch):
    monkeypatch.setattr(orchestrator, "default_llm", lambda: ScriptedLLM([
        submit_outcome(route="other", confidence=0.9, language="en", reason="spam")]))
    task = rpc(client, "SendMessage", {"message": message("Buy cheap watches")})["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_REJECTED"


def test_support_outcome_fixture_is_valid():
    from opspilot.agents.support import SupportOutcome

    SupportOutcome.model_validate(SUPPORT_OUTCOME)
    assert db.query_one("SELECT COUNT(*) AS n FROM customers")["n"] == 5


def test_static_files_revalidate(client):
    response = client.get("/static/js/main.js")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-cache"
