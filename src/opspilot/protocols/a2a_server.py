"""Agent2Agent (A2A) protocol v1.0 server, JSON-RPC binding.

Other agents (a customer's procurement agent, a marketplace agent, a partner's ERP agent) can
discover OpsPilot from its Agent Card and hand it work. Each A2A task wraps one message in the
inbox pipeline, so delegated work gets the same routing, policies, approvals and traces as
email.

Implemented: SendMessage (blocking, or returnImmediately), GetTask, CancelTask.
Not implemented (advertised as such in the card): streaming, push notifications.
Spec: https://a2a-protocol.org/latest/specification/
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from opspilot import __version__
from opspilot.autonomy import orchestrator
from opspilot.core import db, workspace

PROTOCOL_VERSION = "1.0"
router = APIRouter()

STATE = {
    "queued": "TASK_STATE_SUBMITTED",
    "claimed": "TASK_STATE_SUBMITTED",
    "retry": "TASK_STATE_WORKING",
    "routing": "TASK_STATE_WORKING",
    "working": "TASK_STATE_WORKING",
    "completed": "TASK_STATE_COMPLETED",
    "closed": "TASK_STATE_REJECTED",
    "failed": "TASK_STATE_FAILED",
    "cancelled": "TASK_STATE_CANCELED",
}
TERMINAL = {"TASK_STATE_COMPLETED", "TASK_STATE_FAILED", "TASK_STATE_CANCELED", "TASK_STATE_REJECTED"}

SKILLS = [
    {
        "id": "back-office-inbox",
        "name": "Back-office inbox",
        "description": "Send any business message; OpsPilot routes it to support, accounts payable or sales.",
        "tags": ["routing", "triage", "operations"],
        "examples": ["Order O-1003 arrived broken, please refund it."],
    },
    {
        "id": "customer-support",
        "name": "Customer support",
        "description": "Order status, returns, refunds, damaged items and cancellations, within store policy.",
        "tags": ["support", "refunds", "orders"],
        "examples": ["Where is my linen duvet order?"],
    },
    {
        "id": "accounts-payable",
        "name": "Accounts payable",
        "description": "Invoice intake, duplicate and fraud checks, 3-way match against PO and receipts.",
        "tags": ["invoices", "ap", "finance"],
        "examples": ["Invoice OW-2310 for PO-5001: 40 x OAK-ST-01 @ 52.00, total 8,180.00"],
    },
    {
        "id": "sales-qualification",
        "name": "Wholesale lead qualification",
        "description": "Qualifies trade enquiries, enriches the company, assigns an owner and books follow-up.",
        "tags": ["sales", "leads", "b2b"],
        "examples": ["We run 14 hotels and need bedding for 180 rooms by Q2."],
    },
]


def agent_card(base_url: str, slug: str | None = None) -> dict[str, Any]:
    """The card for one client. Each workspace is its own agent, at its own endpoint."""
    p = workspace.profile(slug)
    prefix = f"{base_url}/w/{p.slug}" if slug else base_url
    return {
        "name": f"{p.name} back office",
        "description": f"Autonomous back-office agents for {p.name}: support, accounts payable and sales, "
                       "with human approval for risky actions. Run by OpsPilot.",
        "version": __version__,
        "supportedInterfaces": [
            {"url": f"{prefix}/a2a", "protocolBinding": "JSONRPC", "protocolVersion": PROTOCOL_VERSION},
        ],
        "provider": {"organization": "OpsPilot", "url": base_url},
        "documentationUrl": f"{base_url}/docs",
        "capabilities": {"streaming": False, "pushNotifications": False},
        "defaultInputModes": ["text/plain", "application/json"],
        "defaultOutputModes": ["text/plain", "application/json"],
        "skills": SKILLS,
    }


class A2AError(Exception):
    def __init__(self, code: int, message: str, reason: str, **metadata: Any):
        super().__init__(message)
        self.code, self.message, self.reason, self.metadata = code, message, reason, metadata

    def to_dict(self) -> dict:
        info = {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": self.reason,
                "domain": "a2a-protocol.org"}
        if self.metadata:
            info["metadata"] = {k: str(v) for k, v in self.metadata.items()}
        return {"code": self.code, "message": self.message, "data": [info]}


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _text_of(message: dict) -> str:
    chunks = []
    for part in message.get("parts") or []:
        if "text" in part:
            chunks.append(str(part["text"]))
        elif "data" in part:
            chunks.append(json.dumps(part["data"], ensure_ascii=False))
        elif "url" in part:
            chunks.append(f"[attachment: {part.get('filename') or part['url']}]")
    return "\n".join(chunks).strip()


def build_task(task_id: str, history_length: int | None = None) -> dict:
    row = db.query_one(
        "SELECT t.*, i.status, i.route, i.run_id, i.error FROM a2a_tasks t "
        "JOIN inbound i ON i.id = t.inbound_id WHERE t.id = ?", (task_id,))
    if not row:
        raise A2AError(-32001, "Task not found", "TASK_NOT_FOUND", taskId=task_id)
    state = STATE.get(row["status"], "TASK_STATE_WORKING")
    task: dict[str, Any] = {
        "id": task_id, "contextId": row["context_id"], "status": {"state": state, "timestamp": _now()},
    }
    run = db.query_one("SELECT outcome FROM runs WHERE id = ?", (row["run_id"],)) if row["run_id"] else None
    outcome = json.loads(run["outcome"]) if run and run["outcome"] else None
    pending = db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE run_id = ? AND status = 'pending'",
                           (row["run_id"],))["n"] if row["run_id"] else 0

    note = {
        "TASK_STATE_COMPLETED": f"Handled by the {row['route']} agent."
        + (f" {pending} action(s) are waiting for human approval." if pending else ""),
        "TASK_STATE_REJECTED": "Outside OpsPilot's scope (not a support, invoice or sales matter).",
        "TASK_STATE_FAILED": f"Processing failed: {row['error']}",
        "TASK_STATE_CANCELED": "Canceled before work started.",
    }.get(state)
    if note:
        task["status"]["message"] = {"messageId": f"{task_id}-status", "role": "ROLE_AGENT",
                                     "parts": [{"text": note}], "taskId": task_id, "contextId": row["context_id"]}
    if outcome:
        task["artifacts"] = [{
            "artifactId": f"{task_id}-outcome",
            "name": f"{row['route']} outcome",
            "parts": [{"text": outcome.get("summary", "")},
                      {"data": outcome, "mediaType": "application/json"}],
        }]
    if history_length != 0:
        task["history"] = [json.loads(row["message"])]
    task["metadata"] = {"route": row["route"], "runId": row["run_id"], "pendingApprovals": pending}
    return task


def send_message(params: dict) -> dict:
    message = params.get("message")
    if not isinstance(message, dict) or not message.get("parts"):
        raise A2AError(-32602, "params.message with parts is required", "INVALID_PARAMS")
    if message.get("taskId"):
        raise A2AError(-32004, "Follow-up messages on an existing task are not supported; start a new task.",
                       "UNSUPPORTED_OPERATION", taskId=message["taskId"])
    text = _text_of(message)
    if not text:
        raise A2AError(-32005, "Only text, data and url parts are supported", "CONTENT_TYPE_NOT_SUPPORTED")
    meta = {**(params.get("metadata") or {}), **(message.get("metadata") or {})}
    sender = str(meta.get("sender") or meta.get("from") or "a2a-client@remote.agent")
    subject = str(meta.get("subject") or text.splitlines()[0][:80])
    config = params.get("configuration") or {}
    return_now = bool(config.get("returnImmediately"))

    task_id, context_id = str(uuid.uuid4()), message.get("contextId") or str(uuid.uuid4())
    stored = {**message, "taskId": task_id, "contextId": context_id}
    inbound_id = orchestrator.submit(sender, subject, text, source="a2a",
                                     status="queued" if return_now else "claimed")
    db.execute("INSERT INTO a2a_tasks (id, context_id, inbound_id, message) VALUES (?,?,?,?)",
               (task_id, context_id, inbound_id, json.dumps(stored)))
    if not return_now:
        orchestrator.process(inbound_id)
    return {"task": build_task(task_id, config.get("historyLength"))}


def cancel_task(params: dict) -> dict:
    task_id = params.get("id")
    row = db.query_one("SELECT inbound_id FROM a2a_tasks WHERE id = ?", (task_id,))
    if not row:
        raise A2AError(-32001, "Task not found", "TASK_NOT_FOUND", taskId=task_id)
    db.execute("UPDATE inbound SET status = 'cancelled' WHERE id = ? AND status = 'queued'", (row["inbound_id"],))
    task = build_task(task_id)
    if task["status"]["state"] != "TASK_STATE_CANCELED":
        raise A2AError(-32002, "Task is already being worked or finished", "TASK_NOT_CANCELABLE", taskId=task_id)
    return task


def handle(method: str, params: dict) -> dict:
    if method == "SendMessage":
        return send_message(params)
    if method == "GetTask":
        return build_task(params.get("id", ""), params.get("historyLength"))
    if method == "CancelTask":
        return cancel_task(params)
    if method in {"SendStreamingMessage", "SubscribeToTask", "ListTasks", "GetExtendedAgentCard"} or \
            "PushNotificationConfig" in method:
        raise A2AError(-32004, f"{method} is not supported by this agent", "UNSUPPORTED_OPERATION")
    raise A2AError(-32601, f"Method not found: {method}", "METHOD_NOT_FOUND")


@router.get("/.well-known/agent-card.json")
def well_known_card(request: Request) -> dict:
    return agent_card(str(request.base_url).rstrip("/"))


@router.get("/w/{slug}/.well-known/agent-card.json")
def workspace_card(slug: str, request: Request) -> dict:
    if not workspace.exists(slug):
        raise HTTPException(404, "unknown workspace")
    return agent_card(str(request.base_url).rstrip("/"), slug)


@router.post("/a2a")
async def rpc(request: Request) -> JSONResponse:
    return await _rpc(request, workspace.default_slug())


@router.post("/w/{slug}/a2a")
async def workspace_rpc(slug: str, request: Request) -> JSONResponse:
    if not workspace.exists(slug):
        return JSONResponse({"detail": "unknown workspace"}, status_code=404)
    return await _rpc(request, slug)


def _handle_in(slug: str, method: str, params: dict) -> dict:
    with workspace.use(slug):
        return handle(method, params)


async def _rpc(request: Request, slug: str) -> JSONResponse:
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
    req_id = body.get("id") if isinstance(body, dict) else None
    if not isinstance(body, dict) or body.get("jsonrpc") != "2.0" or not isinstance(body.get("method"), str):
        return JSONResponse({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32600, "message": "Invalid Request"}})

    version = request.headers.get("A2A-Version") or request.query_params.get("A2A-Version") or "0.3"
    try:
        if version != PROTOCOL_VERSION:
            raise A2AError(-32009, f"A2A-Version {version} is not supported; send A2A-Version: 1.0",
                           "VERSION_NOT_SUPPORTED", supported=PROTOCOL_VERSION)
        from starlette.concurrency import run_in_threadpool

        result = await run_in_threadpool(_handle_in, slug, body["method"], body.get("params") or {})
        return JSONResponse({"jsonrpc": "2.0", "id": req_id, "result": result},
                            headers={"A2A-Version": PROTOCOL_VERSION})
    except A2AError as exc:
        return JSONResponse({"jsonrpc": "2.0", "id": req_id, "error": exc.to_dict()},
                            headers={"A2A-Version": PROTOCOL_VERSION})
