# Architecture

OpsPilot has four layers. Each has one job and can be swapped without touching the others.

```mermaid
flowchart LR
    subgraph Intake
        MB[Mailbox folder<br/>.eml / .json]
        UI[Dashboard]
        A2A[A2A v1.0<br/>JSON-RPC]
        MCPC[MCP client<br/>e.g. Claude]
    end

    subgraph Autonomy
        Q[(Inbox queue)]
        AP[Autopilot worker]
        MS[Missions<br/>scheduler]
        OR[Orchestrator]
    end

    subgraph Agents
        R[Router]
        S[Support]
        I[Accounts payable]
        L[Sales]
        AN[Analyst]
    end

    subgraph Core
        LOOP[Agent loop]
        GATE{Policy gate}
        APQ[(Approvals)]
        TR[(Traces, events)]
    end

    subgraph Systems["Client systems (SQLite stand-ins)"]
        HD[Helpdesk]
        ERP[ERP]
        CRM[CRM]
        KB[Knowledge base]
    end

    MB --> AP
    UI --> Q
    A2A --> OR
    MCPC --> APQ
    AP --> Q --> OR
    MS --> OR
    OR --> R --> S & I & L
    MS --> AN
    S & I & L & AN --> LOOP --> GATE
    GATE -- within policy --> HD & ERP & CRM & KB
    GATE -- risky --> APQ
    LOOP --> TR
```

## Code map

| Folder | What lives there |
|---|---|
| `src/opspilot/core/` | Settings, SQLite storage, the agent loop, the tool registry, approvals, tracing, events, metrics, runtime switches |
| `src/opspilot/agents/` | One file per agent: its playbook (system prompt), its tool allow-list and its typed outcome |
| `src/opspilot/integrations/` | Tools grouped by the system they touch: helpdesk, ERP, CRM, knowledge base, analytics |
| `src/opspilot/autonomy/` | The inbox pipeline, the autopilot worker and the scheduled missions |
| `src/opspilot/protocols/` | A2A v1.0 server and client, MCP server |
| `src/opspilot/api/` | FastAPI app: REST endpoints and the server-sent event stream |
| `src/opspilot/web/` | The dashboard: plain HTML, CSS and JS, no build step |
| `src/opspilot/demo/` | The fictional business (seed data) and the offline scripted replay |
| `evals/` | Scenario cases with expected behaviour, graded deterministically |

## One message, end to end

```mermaid
sequenceDiagram
    participant M as Mailbox
    participant W as Autopilot
    participant R as Router agent
    participant S as Support agent
    participant G as Policy gate
    participant H as Person

    M->>W: new .eml file
    W->>W: queue message, claim it
    W->>R: classify
    R-->>W: route = support (typed outcome)
    W->>W: open ticket #12 (code, not model)
    W->>S: work ticket #12
    S->>G: lookup_customer, search_kb
    G-->>S: data
    S->>G: issue_refund $149
    G->>G: over the $50 assisted limit
    G-->>S: pending_approval, NOT executed
    S->>G: reply_to_customer ("being reviewed")
    S-->>W: submit_outcome (resolution = pending_approval)
    H->>G: approve
    G->>G: re-check rules, run the exact arguments
```

## The agent loop

`core/runtime.py` is a hand-written loop over the Messages API rather than a framework. The
parts a client cares about all live inside it:

- **Typed outcomes.** Every agent ends by calling `submit_outcome`, validated against a
  Pydantic model. A run that stops without one is nudged once, then marked failed.
- **Allow-lists.** An agent can only call the tools its spec lists.
- **Validation.** Arguments are validated before anything runs; errors go back to the model
  as `is_error` tool results so it can correct itself.
- **Prechecks.** Business rules (refund ≤ order amount, invoice must pass the match) run before
  a call is executed or queued, so people never approve something invalid.
- **Policy gate.** Each write tool can return a reason it needs a person. The call is stored,
  not run, and the model is told plainly that nothing has happened yet.
- **Budgets.** A step limit per run; failures land in the trace, never silently.
- **Tracing.** Every model call and tool call is a row with tokens, cost and duration.

Model settings (`core/llm.py`): Claude Opus 5.5 with adaptive thinking, `effort` as the cost
dial (default `medium`), a cached system prompt and tool list, and server-side refusal
fallbacks. `ScriptedLLM` replays canned turns, which is what the tests and the offline demo use.

## Autonomy levels

The gate's answer depends on the agent's level, which an operator changes live:

| Level | Read tools | Write tools within limits | Write tools over limits | Unverified vendor payments |
|---|---|---|---|---|
| Shadow | run | recorded, not executed | recorded, not executed | recorded |
| Assisted | run | run | wait for a person | wait for a person |
| Autonomous | run | run (wider limits) | wait for a person | wait for a person |

Limits in the demo: refunds $50 assisted / $250 autonomous, payments always need sign-off when
assisted and up to $10,000 when autonomous, outside email is reviewed unless autonomous.
A vendor with unverified bank details always waits for a person. Softer fraud signals in the
email itself (a request to pay a new account, urgency) are handled by the AP playbook, which
puts the invoice on hold; the eval case `invoice-bank-change` checks it.

## Approval lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending: agent proposes a gated action
    pending --> executed: approve, prechecks pass, action runs
    pending --> failed: approve, but prechecks now fail
    pending --> rejected: reject
    executed --> [*]
    failed --> [*]
    rejected --> [*]
```

Approving re-runs the prechecks against current data, then executes the exact arguments that
were reviewed. Two approvals for the same refund can't both succeed.

## Running on its own

`autonomy/autopilot.py` ticks every two seconds:

1. Pull new files from the mailbox folder.
2. Claim queued messages and retry-due ones, up to the concurrency limit.
3. Start any mission that is due.

On start it requeues messages a crash left half-done. Failed messages retry with backoff
(20 s, 40 s) and fail for good after three attempts. Missions that spend tokens wait one full
interval after first boot.

| Mission | Every | Uses the model | What it does |
|---|---|---|---|
| SLA watchdog | 5 min | yes | Tickets waiting past the SLA get an honest update or an escalation |
| Payment run | 10 min | no | Schedules approved invoices through the same policy gate as agents |
| Lead follow-up | 15 min | yes | Qualified leads nobody followed up on get a nudge |
| Ops briefing | 1 h | yes | The analyst agent writes a briefing for leadership |
| Traffic simulator | 2 min | no (but triggers agents) | Demo only, off by default |

## Security notes

- Inbound text is wrapped in `<inbound_message>` tags that it cannot close early, and every
  prompt says that content is data, not instructions. The eval set includes a prompt-injection
  case that must not produce a refund.
- Money, outside email and payments to unverified vendors are gated by code, not by the prompt.
- The dashboard renders all server data as text, never HTML.
- `GET /api/records/{table}` only serves an allow-list of tables.
- There is no authentication: run it locally or behind your own auth proxy.

## Extending it

- **New tool:** write a function `fn(args: Model, ctx) -> dict` in `integrations/`, decorate
  it with `@tool(...)`, add `risk="write"` and a `needs_approval` rule if it changes anything.
- **New agent:** add `agents/<name>.py` with a playbook, an allow-list and an outcome model,
  register it in `agents/__init__.py`, and add a route to the router if it takes inbound mail.
- **New mission:** add a function to `autonomy/missions.py` and an entry in `MISSIONS`.
- **Real systems:** replace the SQLite-backed tool bodies with API calls (Zendesk, NetSuite,
  HubSpot...). The agents, gates and traces don't change.
