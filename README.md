# OpsPilot

**Deploy back-office AI agents for every client, prove they're safe on each client's own data,
and bill per outcome.**

[![CI](https://github.com/arturbordignon/opspilot/actions/workflows/ci.yml/badge.svg)](https://github.com/arturbordignon/opspilot/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-23408e)
![A2A](https://img.shields.io/badge/A2A-v1.0-23408e)
![MCP](https://img.shields.io/badge/MCP-server-23408e)
![License: MIT](https://img.shields.io/badge/license-MIT-3e7b5e)

![OpsPilot running: a vendor invoice arrives and the payables agent works it step by step, then a person edits a $149 refund down to $100 before approving, and the correction becomes a lesson](docs/img/demo.gif)

OpsPilot runs a company's inbox end to end. A router agent reads each message and hands it to
a specialist that looks things up, applies the company's own rules and acts: it refunds orders,
matches invoices against purchase orders, qualifies trade leads and writes back. It works on
its own, around the clock, and asks a person only when it should.

Its dashboard treats the agents as **teammates**: each has a face and a live status line, every
case reads as a checklist the agent fills in while it works ("Found Sofia's order", "Refund of
$149 is waiting for you"), and everything that needs a person waits in one column.

It is built for the people who deploy agents for others: **agencies, freelancers and
forward-deployed engineers**. One install serves many client businesses, each fully isolated,
each with its own rules, trust level and monthly statement.

> The two demo clients, Brightline Home Goods and Lumen Coffee Roasters, and everyone in their
> data are fictional.

## Why it's different

Most agent projects stop at "the agent can call tools". The hard part of putting agents into a
real business is everything around that, and that's what OpsPilot is:

| Question a client asks | What OpsPilot does |
|---|---|
| *Will it do something stupid with my money?* | Limits are enforced in code, never by the prompt. Risky actions wait for a person, who can **edit them before approving** (refund $149 → $100). Unverified vendor bank details are always held. A **circuit breaker** demotes an agent people keep correcting, and a **budget guard** pauses a client whose daily AI spend runs out. |
| *Can I change how it behaves without a developer?* | A **policy studio**: limits and house rules in plain language, versioned, with a diff and a **what-if replay** of the last 30 days before you publish ("this change would have let $149 out without review"). |
| *Does it learn from mistakes?* | Every rejection, edit and disagreement becomes a **lesson** the agent reads on every case, and can be exported as a regression test. |
| *When can I trust it more?* | Autonomy is a dial (**shadow → assisted → autonomous**) that's earned. A **trust engine** scores each agent from the review history and recommends promotion or demotion with the evidence. New clients start in shadow mode. |
| *Is it worth what I pay?* | An **outcome ledger** prices every closed case (ticket resolved, overcharge caught, lead qualified) from the client's price book, against its AI cost and the value delivered: hours saved, money protected, pipeline. Monthly statement per client. |
| *Can my other systems use it?* | Each client is its own **A2A v1.0** agent at `/w/<client>/a2a`, and an **MCP** server lets Claude or any assistant run the agency from chat. |

The business case, pricing models and unit economics: [docs/product.md](docs/product.md).

## A tour

<table>
<tr>
<td colspan="2"><img src="docs/img/home.png" alt="Home: three agents with live status lines, each case told step by step, and a Needs you column of approvals"><br><b>Home.</b> The agents as teammates: what each is doing now, every case told step by step, and everything that needs you in one column.</td>
</tr>
<tr>
<td width="50%"><img src="docs/img/policy.png" alt="Policy studio: limits, house rules, owners, a diff of unpublished changes and the what-if replay"><br><b>Policy studio.</b> Edit limits and house rules, see the diff, replay the last 30 days, publish.</td>
<td width="50%"><img src="docs/img/trust.png" alt="Agents and trust: per-agent trust score, evidence and promotion recommendation, plus lessons from reviewers"><br><b>Agents and trust.</b> Autonomy earned from evidence, and what people taught each agent.</td>
</tr>
<tr>
<td><img src="docs/img/value.png" alt="Value and billing: billed, margin, value delivered, statement with downloads"><br><b>Value and billing.</b> What the client got, what it cost, the statement to send.</td>
<td><img src="docs/img/clients.png" alt="All clients: agency roster with health, trust, outcomes, billed, margin and value"><br><b>All clients.</b> The agency's roster: health, trust, money, AI spend today.</td>
</tr>
<tr>
<td><img src="docs/img/home-dark.png" alt="Home in dark mode for Lumen Coffee Roasters"><br><b>Dark mode.</b> Every view in light and dark, from one token system.</td>
<td><img src="docs/img/styleguide.png" alt="The Tandem design system style guide"><br><b>Tandem.</b> The design system: agents as teammates, narrated steps, one accent. Live at <code>/styleguide</code>.</td>
</tr>
</table>

## Quick start

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/) (or plain `pip`).

```bash
git clone https://github.com/arturbordignon/opspilot.git
cd opspilot
uv venv && uv pip install -e ".[dev]"
```

### Watch it run, no API key

Demo mode runs the whole product on its own: the agents replay scripted decisions, live and
paced, through the real tools, gates, review queue, ledger and traces. New messages keep
arriving and each demo client starts over when it has seen them all. Nothing calls a model.

```bash
.venv/bin/opspilot serve --demo
```

It is also what the public demo runs; see [Deploy the public demo](#deploy-the-public-demo).

### Explore it offline, no API key

The demo resets two clients and replays scripted agent decisions through the real tools,
gates, review queue, ledger and traces, plus a month of review history. Only the model's
choices are canned.

```bash
.venv/bin/opspilot demo
.venv/bin/opspilot serve
```

Open http://127.0.0.1:8000. Things to try:

- **Home:** approve the Greenleaf email, or edit the $149 refund down before approving. Watch the lesson appear under *Agents and trust*.
- **Policy:** raise the refund limit to $200 and press *Test on the last 30 days*.
- **Agents and trust:** Brightline's support agent has earned autonomous; Lumen's sales agent, still in shadow, has earned assisted.
- **All clients:** add a client. It starts in shadow mode with an empty policy to write.
- **Switch the theme** from the sidebar, or open `/styleguide`.

### Run it live with Claude

```bash
ant auth login   # or: export ANTHROPIC_API_KEY=...
.venv/bin/opspilot serve
```

Give it work by writing to a client's inbox in the dashboard, dropping `.eml` files into
`data/workspaces/<client>/mailbox/`, sending a task over A2A (`examples/a2a/send-task.sh`), or
from the terminal: `opspilot -w lumen run --scenario support-grinder`.

### Using your Claude subscription

OpsPilot's agents call Claude through Anthropic's API, which is billed separately from Claude Pro
and Max subscriptions. A subscription login can't power OpsPilot directly, and Anthropic's terms
don't allow apps to use one ([legal and compliance](https://code.claude.com/docs/en/legal-and-compliance.md)).
What does work:

- **Max or Ultra plan:** these include monthly API credits once you link a Claude Console
  organization ([API credits for subscribers](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers)).
  Sign in to that organization with `ant auth login` and OpsPilot runs on those credits. Pro plans
  don't include API credits.
- **Any plan, from Claude Code:** connect OpsPilot's MCP server to Claude Code, signed in with your
  own subscription, and work OpsPilot from chat: see what's waiting, approve or edit a refund, check
  trust scores, pull a statement. The agents that work the inbox on their own still need API access.

  ```bash
  claude mcp add opspilot -e OPSPILOT_DATA="$PWD/data" -- "$PWD/.venv/bin/opspilot" mcp
  ```

- **No key and no subscription:** `opspilot serve --demo` runs the whole product with scripted agents.

### Docker

```bash
ANTHROPIC_API_KEY=... docker compose up --build
```

## Deploy the public demo

The repository has ready configs for a public demo: scripted agents on a loop, no API key,
nothing stored, adding clients turned off, and a banner telling visitors what they're seeing.

- **Render:** [one-click deploy](https://render.com/deploy?repo=https://github.com/arturbordignon/opspilot)
  from [`render.yaml`](render.yaml) on the free plan.
- **Fly.io:** `fly launch --copy-config --no-deploy` (pick an app name), then `fly deploy`, from
  [`fly.toml`](fly.toml). Machines stop when idle and start on the next visit.
- **Anywhere with Docker:** `docker run -p 8000:8000 -e OPSPILOT_DEMO=1 <image>`.

## How it works

```mermaid
flowchart LR
    IN[Mailbox, dashboard,<br/>A2A, MCP] --> AP[Autopilot<br/>per client]
    AP --> R[Router] --> S[Support] & I[Accounts payable] & L[Sales]
    POL[(Policy + lessons)] --> S & I & L
    S & I & L --> G{Policy gate}
    G -- within limits --> SYS[(Client systems)]
    G -- risky --> Q[Review queue] --> P((Person))
    P -- approve or edit --> SYS
    P -- reject or disagree --> LES[Lessons + trust]
    S & I & L --> LED[(Outcome ledger)]
```

- **One set of agents, many clients.** Playbooks are generic; each client's profile, house
  rules, owners and lessons are assembled into the prompt per case.
- **A hand-written agent loop** over the Claude Messages API (under 200 lines), so approvals,
  tracing, budgets and typed outcomes sit in the loop instead of behind a framework.
- **Code where it must be exact.** Opening tickets, the 3-way match, duplicate checks, refund
  ceilings and the ledger are plain functions; the model reads, judges and writes.
- **Everything traced.** Every model call and tool call, with tokens, cost and time.

Details, diagrams and extension points: [docs/architecture.md](docs/architecture.md). How I'd
roll it out at a client: [docs/case-study.md](docs/case-study.md). The design system:
[docs/design-system.md](docs/design-system.md).

## The agents

| Agent | Handles | Acts on its own (within limits) | Waits for a person |
|---|---|---|---|
| Router | Every inbound message | Routes, or closes it as out of scope | |
| Support | Orders, returns, refunds, damage, cancellations | Looks up, answers from the help articles, cancels, refunds | Refunds over the limit, anything outside the house rules |
| Accounts payable | Vendor invoices | Extracts, checks duplicates, runs the 3-way match, holds exceptions | Payments over the limit, vendor emails, possible fraud |
| Sales | Wholesale and trade enquiries | Deduplicates, enriches, scores with the client's rubric, assigns an owner | Outbound emails |
| Analyst | The system itself | Writes a briefing with autonomy recommendations | |

Scheduled missions run for every client: an SLA watchdog, a payment run, lead follow-ups and
the ops briefing.

## For other agents and assistants

**A2A v1.0** (JSON-RPC binding): each client publishes an agent card at
`/w/<client>/.well-known/agent-card.json`. `SendMessage` (blocking or `returnImmediately`),
`GetTask` and `CancelTask` are implemented; delegated tasks get the same policy, review and
billing as email.

```bash
.venv/bin/opspilot a2a send http://127.0.0.1:8000/w/lumen "My espresso arrived stale" --sender ben.walker@example.com
```

**MCP**: `opspilot mcp` (install the `mcp` extra). Tools include `list_clients`,
`agency_overview`, `list_pending_approvals`, `approve_action` (with optional edits),
`reject_action`, `agent_trust`, `set_agent_autonomy`, `client_value`, `monthly_statement` and
`get_run`. Example config: [examples/mcp](examples/mcp/claude_desktop_config.json).

## Command line

```bash
opspilot serve                         # dashboard, API, A2A and the autopilot
opspilot serve --demo                  # public demo: scripted agents on a loop, no API key
opspilot demo                          # reset and replay the demo clients
opspilot workspace list
opspilot workspace create harbor --name "Harbor Dental" --template blank
opspilot -w lumen approvals            # what's waiting for a person
opspilot -w lumen trust                # trust scores and recommendations
opspilot -w brightline statement --month 2026-12 --csv
opspilot eval                          # live scenario evals (calls Claude)
opspilot --version
```

## Evals and tests

`evals/cases.json` holds 17 scenarios graded deterministically, with no model as judge. Each is
checked on route, typed outcome fields, tools that must or must not be called, actions held
for approval, and the final database state. Each runs in a fresh client workspace against the
live model:

```bash
.venv/bin/opspilot eval --only support-injection invoice-bank-change
```

The unit tests run offline, covering client isolation, policy versioning, the simulator, trust
and the circuit breaker, lessons, the ledger, A2A and the API:

```bash
.venv/bin/pytest -q
```

## Project layout

```
.
├── src/opspilot/
│   ├── core/            agent loop, workspaces, policy, approvals, lessons, trust, ledger, simulator
│   ├── agents/          router, support, invoices, leads, analyst
│   ├── integrations/    tools for the helpdesk, ERP, CRM, knowledge base, analytics
│   ├── autonomy/        inbox pipeline, autopilot worker, scheduled missions
│   ├── protocols/       A2A server and client, MCP server
│   ├── api/             FastAPI app with operations, governance, business and agency routers
│   ├── web/             dashboard on the Tandem design system (CSS tokens, ES modules, no build)
│   ├── demo/            client templates, the offline replay and the live demo mode
│   ├── evals.py         eval runner and grader
│   └── cli.py           the `opspilot` command
├── evals/cases.json     scenarios and expected behaviour
├── examples/            sample mail, an A2A script, an MCP config
├── site/                marketing website: landing page and use cases (static HTML)
├── tests/               offline test suite
└── docs/                product, architecture, case study, design system, screenshots
```

## Configuration

Environment variables ([`.env.example`](.env.example)) cover the runtime only: `OPSPILOT_MODEL`
(default `claude-opus-5-5`), `OPSPILOT_EFFORT` (default `medium`, the main cost dial),
`OPSPILOT_DATA`, `OPSPILOT_WORKSPACE`, `OPSPILOT_CONCURRENCY`, `OPSPILOT_AUTOPILOT`, and
`OPSPILOT_DEMO` with its pacing (`OPSPILOT_DEMO_PACE`, `_GAP`, `_HOLD`).

Business rules are per client and live in the product: limits, house rules and owners in the
**Policy** view (versioned); price book, hourly rate, daily AI budget and brand colour in
**Client settings**.

## Roadmap

- Connectors: Gmail and IMAP, Shopify, Zendesk, QuickBooks and Xero, HubSpot
- Authentication with roles, and a branded client portal
- Stripe metering from the outcome ledger
- More templates: dental clinics, property management, logistics
- WhatsApp as a channel; A2A streaming and push notifications

## Contributing

Bug reports, eval cases for things the agents get wrong, new client templates and real
connectors are all welcome. [CONTRIBUTING.md](CONTRIBUTING.md) covers setup, the checks to run
(`make check`, all offline) and how to add a tool, an agent behaviour, a template or an eval
case. Please report security problems privately, as described in [SECURITY.md](SECURITY.md).
Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE)
