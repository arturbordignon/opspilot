#!/usr/bin/env sh
# Hand a client's back office a task over A2A v1.0 (JSON-RPC binding), the way another agent would.
# Each client is its own agent at /w/<client>.
# Usage: ./send-task.sh [client-base-url]     e.g. http://localhost:8000/w/lumen
set -eu
BASE="${1:-http://localhost:8000/w/brightline}"

echo "Agent card:"
curl -s "$BASE/.well-known/agent-card.json" | python3 -m json.tool | head -20

printf "\nSendMessage (blocks until the agents finish):\n"
curl -s "$BASE/a2a" \
  -H 'Content-Type: application/json' \
  -H 'A2A-Version: 1.0' \
  -d '{
    "jsonrpc": "2.0", "id": 1, "method": "SendMessage",
    "params": {
      "message": {
        "messageId": "example-1",
        "role": "ROLE_USER",
        "parts": [{"text": "Hello, I ordered a linen duvet set on Dec 2 and it still has not arrived."}],
        "metadata": {"sender": "daniel.okafor@example.com", "subject": "Duvet not here yet"}
      }
    }
  }' | python3 -m json.tool
