"""Minimal A2A v1.0 client: discover an agent from its card and send it a task.

Used by `opspilot a2a send` and by tests. Any A2A v1.0 JSON-RPC agent works, not only OpsPilot.
"""

from __future__ import annotations

import json
import urllib.request
import uuid
from typing import Any

HEADERS = {"Content-Type": "application/json", "A2A-Version": "1.0"}


def _http(url: str, payload: dict | None = None, timeout: float = 300) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=HEADERS, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - URL given by the operator
        return json.loads(resp.read())


def fetch_card(base_url: str) -> dict:
    return _http(base_url.rstrip("/") + "/.well-known/agent-card.json")


def endpoint(card: dict) -> str:
    for iface in card.get("supportedInterfaces", []):
        if iface.get("protocolBinding") == "JSONRPC" and iface.get("protocolVersion", "").startswith("1."):
            return iface["url"]
    raise ValueError("agent has no A2A 1.x JSON-RPC interface")


def call(url: str, method: str, params: dict) -> Any:
    reply = _http(url, {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": method, "params": params})
    if "error" in reply:
        err = reply["error"]
        raise RuntimeError(f"A2A error {err['code']}: {err['message']}")
    return reply["result"]


def send_text(base_url: str, text: str, *, sender: str = "", subject: str = "",
              return_immediately: bool = False) -> dict:
    url = endpoint(fetch_card(base_url))
    metadata = {k: v for k, v in {"sender": sender, "subject": subject}.items() if v}
    return call(url, "SendMessage", {
        "message": {"messageId": str(uuid.uuid4()), "role": "ROLE_USER", "parts": [{"text": text}],
                    "metadata": metadata},
        "configuration": {"returnImmediately": return_immediately, "acceptedOutputModes": ["text/plain"]},
    })
