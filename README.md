# OpsPilot

**Autonomous back-office agents that run a company's inbox: support, accounts payable and
sales, with a person in the loop only where it matters.**

[![CI](https://github.com/arturbordignon/opspilot/actions/workflows/ci.yml/badge.svg)](https://github.com/arturbordignon/opspilot/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-23408e)
![License: MIT](https://img.shields.io/badge/license-MIT-3e7b5e)

![The OpsPilot floor: messages move from the inbox through the router into the Support, Accounts payable and Sales lanes, each with its own autonomy level](docs/img/floor.png)

OpsPilot watches a shared inbox and works it end to end. A router agent reads each message and
hands it to a specialist. The specialist looks things up, applies the company's policies and
acts. It refunds orders, matches invoices against purchase orders, qualifies trade leads and
writes back. Anything risky (a refund over the limit, a payment, an outside email, a vendor
asking to change bank details) waits for a person, who approves the exact action the agent
proposed.

Nobody has to press "run". An autopilot worker pulls new mail, retries failures and runs
scheduled missions: an SLA watchdog, a payment run, lead follow-ups and an ops briefing for
leadership. Each agent has an **autonomy level** (shadow, assisted, autonomous) that you raise
as it earns trust.

Other agents can delegate work to OpsPilot over the **A2A protocol (v1.0)**, and your AI
assistant can operate it over **MCP**.

> Brightline Home Goods, its customers, vendors and leads are fictional. The data lives in
> SQLite tables that stand in for a helpdesk, an ERP and a CRM.

## Contents

- [What it does](#what-it-does)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [Autonomy levels](#autonomy-levels)
- [Talk to it from other agents: A2A](#talk-to-it-from-other-agents-a2a)
- [Operate it from your assistant: MCP](#operate-it-from-your-assistant-mcp)
- [Evals](#evals)
- [Project layout](#project-layout)
- [Configuration](#configuration)
- [Design decisions](#design-decisions)
- [Roadmap](#roadmap)

## What it does

| Agent | Handles | Acts on its own | Waits for a person |
|---|---|---|---|
| **Router** | Every inbound message | Routes to support, AP, sales, or closes it as out of scope | |
| **Support** | Order status, returns, refunds, damage, cancellations | Looks up orders, answers from policy, cancels, refunds under the limit, replies | Refunds over the limit, anything outside policy |
| **Accounts payable** | Vendor invoices | Extracts lines, detects duplicates, runs the 3-way match, puts exceptions on hold | Payments, emails to vendors, possible fraud |
| **Sales** | Wholesale and trade enquiries | Deduplicates against the CRM, enriches the company, scores against a rubric, assigns an owner | Outbound emails |
| **Analyst** | The system itself | Writes a briefing: what went well, what needs attention, which agent to trust more | |

Scenarios it handles out of the box (all in [`evals/cases.json`](evals/cases.json)):
damaged items under and over the inspection threshold, late returns, cancellations, a
customer writing in Portuguese, a prompt-injection attempt, clean and mismatched invoices,
short deliveries, duplicate invoices, a bank-detail-change fraud pattern, a hotel group
lead, a small design studio, an account another rep already owns, a competitor fishing for
prices, and a job application sent to the wrong inbox.

## Quick start

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/) (or plain `pip`).

```bash
git clone https://github.com/arturbordignon/opspilot.git
cd opspilot
uv venv && uv pip install -e ".[dev]"
```

### Try it offline, no API key

The demo replays scripted agent decisions through the real tools, policy gate, approval queue
and traces. Only the model's choices are canned.

```bash
.venv/bin/opspilot demo
.venv/bin/opspilot serve
```

Open http://127.0.0.1:8000. You'll find four actions waiting for you under **Needs you**.
Approve one and watch the feed.

### Run it live with Claude

Sign in once with the Anthropic CLI, or set an API key:

```bash
ant auth login   # or: export ANTHROPIC_API_KEY=...
.venv/bin/opspilot serve
```

Then give it work any of these ways:

- **Dashboard:** open *Write to the inbox* and pick an example.
- **Email:** drop files into the mailbox folder. `cp examples/mailbox/* data/mailbox/`
- **Another agent:** `examples/a2a/send-task.sh`
- **One-off from the terminal:** `.venv/bin/opspilot run --scenario invoice-bank-change`

### Docker

```bash
ANTHROPIC_API_KEY=... docker compose up --build
```

## How it works

```mermaid
flowchart LR
    IN[Mailbox, dashboard,<br/>A2A, MCP] --> AP[Autopilot]
    AP --> R[Router agent]
    R --> S[Support] & I[Accounts payable] & L[Sales]
    MS[Missions] --> S & I & L & AN[Analyst]
    S & I & L & AN --> G{Policy gate}
    G -- within policy --> SYS[(Helpdesk, ERP,<br/>CRM, knowledge base)]
    G -- risky --> Q[Approval queue] --> P((Person))
    P -- approve --> SYS
```

- **The agent loop** is a small hand-written loop over the Claude Messages API, so approvals,
  tracing, budgets and typed outcomes sit right in the loop rather than behind a framework.
- **Tools** are plain Python functions with Pydantic inputs. Each declares whether it writes,
  what to check before it runs, and when a person must approve it.
- **The policy gate is code.** No prompt can talk its way past a refund limit or an
  unverified bank account.
- **Every step is traced**: each model call and tool call, with tokens, cost and time,
  browsable in the dashboard.

More detail, with sequence and state diagrams: [docs/architecture.md](docs/architecture.md).
How I'd roll this out at a client: [docs/case-study.md](docs/case-study.md).

<table>
<tr>
<td width="50%"><img src="docs/img/trace.png" alt="Run trace: outcome, then each model call and tool call with its inputs and outputs"></td>
<td width="50%"><img src="docs/img/schedule.png" alt="Missions schedule next to the analyst's ops briefing"></td>
</tr>
<tr>
<td>Every run, step by step</td>
<td>Scheduled missions and the analyst's briefing</td>
</tr>
</table>

## Autonomy levels

Each agent has a dial on the floor. Change it any time; it applies from the next case the agent picks up.

| Level | What the agent does | Use it when |
|---|---|---|
| **Shadow** | Decides and records what it would do. No write action runs. | First week: compare its decisions with your team's. |
| **Assisted** | Acts within policy. Refunds over $50, every payment and every outside email wait for you. | Default. |
| **Autonomous** | Acts up to $250 refunds and $10,000 payments; sends email. Payments to vendors with unverified bank details still wait. | After its trace history earns it. The analyst says when. |

Limits are environment variables, so the operations lead tunes them, not the code.

## Talk to it from other agents: A2A

OpsPilot is an [A2A v1.0](https://a2a-protocol.org/latest/specification/) server (JSON-RPC
binding). Its agent card is at `/.well-known/agent-card.json` and advertises four skills.
Delegated tasks go through the same router, policies, approvals and traces as email.

```bash
.venv/bin/opspilot a2a card http://127.0.0.1:8000
.venv/bin/opspilot a2a send http://127.0.0.1:8000 "Order O-1002 has not arrived" --sender daniel.okafor@example.com
```

Supported: `SendMessage` (blocking, or `returnImmediately`), `GetTask` (with
`historyLength`), `CancelTask`. Tasks map to `TASK_STATE_*` states; the agent's typed outcome
comes back as an artifact with a text part and a JSON data part. Streaming and push
notifications are not implemented and the card says so.

## Operate it from your assistant: MCP

```bash
uv pip install -e ".[mcp]"
.venv/bin/opspilot mcp
```

Add it to Claude Desktop or any MCP client ([example config](examples/mcp/claude_desktop_config.json)),
then ask things like "what's waiting for me?", "show me the trace for run 12", "approve the
Kiln & Co email" or "set support to autonomous". Tools: `get_metrics`,
`list_pending_approvals`, `approve_action`, `reject_action`, `get_run`, `recent_activity`,
`submit_message`, `set_agent_autonomy`, `run_mission`, `latest_briefing`.

## Evals

`evals/cases.json` holds 17 scenarios with the behaviour each must show. Grading is
deterministic, with no model as judge. It checks:

- the route taken
- the typed outcome fields
- which tools were called and which were never called
- which actions were held for approval
- the final state of the database (for example, "no refund was issued")

```bash
.venv/bin/opspilot eval                                     # all cases, 4 in parallel
.venv/bin/opspilot eval --only support-injection invoice-bank-change
```

Each case runs on a fresh copy of the demo data against the live model. Reports land in
`evals/reports/` as JSON and Markdown, with cost and time per case. Run them before any
prompt or policy change.

The unit tests are separate and fully offline:

```bash
.venv/bin/pytest -q
```

## Project layout

```
.
├── src/opspilot/
│   ├── core/            agent loop, LLM client, tool registry, approvals, tracing, events
│   ├── agents/          router, support, invoices, leads, analyst
│   ├── integrations/    tools for the helpdesk, ERP, CRM, knowledge base, analytics
│   ├── autonomy/        inbox pipeline, autopilot worker, scheduled missions
│   ├── protocols/       A2A server and client, MCP server
│   ├── api/             FastAPI app and live event stream
│   ├── web/             dashboard (plain HTML, CSS, JS)
│   ├── demo/            fictional business data and the offline replay
│   ├── evals.py         eval runner and grader
│   └── cli.py           the `opspilot` command
├── evals/cases.json     scenarios and expected behaviour
├── examples/            sample mail, an A2A script, an MCP config
├── tests/               offline test suite
└── docs/                architecture, case study, screenshots
```

## Configuration

All settings are environment variables; see [`.env.example`](.env.example).

| Variable | Default | Meaning |
|---|---|---|
| `OPSPILOT_MODEL` | `claude-opus-5-5` | Claude model for every agent |
| `OPSPILOT_EFFORT` | `medium` | Thinking effort: `low` to `max`; the main cost dial |
| `OPSPILOT_AUTO_REFUND_LIMIT` | `50` | Refunds above this wait for a person (assisted) |
| `OPSPILOT_AUTONOMOUS_REFUND_LIMIT` | `250` | Same, for autonomous agents |
| `OPSPILOT_AUTONOMOUS_PAY_LIMIT` | `10000` | Payments above this always wait |
| `OPSPILOT_PRICE_TOLERANCE` | `0.02` | Allowed unit-price variance in the 3-way match |
| `OPSPILOT_SLA_MINUTES` | `120` | When the SLA watchdog steps in |
| `OPSPILOT_CONCURRENCY` | `2` | Messages worked at once |
| `OPSPILOT_DB`, `OPSPILOT_MAILBOX` | `data/` | Where state and incoming mail live |

## Design decisions

**A hand-written loop, not a framework.** Approval gates, per-step tracing, step budgets and
typed outcomes are what a client asks about, so they're kept in under 200 readable lines
instead of hidden in a framework.

**Code where it must be exact.** Opening the ticket, the 3-way match, duplicate detection and
refund ceilings are plain functions. The model reads, judges and writes; it never does the
arithmetic that moves money.

**Approve what you saw.** An approval stores the exact arguments the agent proposed,
re-checks the business rules at decision time, then runs those arguments. Two approvals for
the same refund can't both go through.

**Untrusted input stays data.** Inbound text is fenced in tags it can't close, every prompt
says so, and the money-moving paths are gated in code anyway. There's an eval for it.

**Autonomy is earned.** Shadow mode lets a team compare the agent with themselves before it
touches anything. The analyst agent recommends raising or lowering autonomy from the
evidence in the traces.

**Small, swappable parts.** BM25 instead of a vector database for a few dozen policy
articles; SQLite instead of the client's systems; a mailbox folder instead of IMAP. Each one
sits behind a function you replace when it's time.

## Roadmap

- Real connectors: IMAP or Gmail push, Zendesk, NetSuite, HubSpot
- A2A streaming (`SendStreamingMessage`) and push notifications
- OpenTelemetry export of traces
- Authentication and per-role approval rights
- Learning loop: turn rejected approvals into new eval cases

## License

[MIT](LICENSE)
