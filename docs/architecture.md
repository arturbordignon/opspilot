# Architecture

OpsPilot runs the same agents for many client businesses. Each client is a **workspace** with
its own database, mailbox, policy and A2A endpoint; everything below a request or a job runs
inside one workspace.

```mermaid
flowchart LR
    subgraph Intake["Intake, per client"]
        MB[Mailbox folder]
        UI[Dashboard]
        A2A["A2A v1.0<br/>/w/&lt;client&gt;/a2a"]
        MCPC[MCP client]
    end

    subgraph Autonomy
        AP[Autopilot<br/>every client]
        MS[Missions]
        OR[Orchestrator]
        BG{Budget guard}
    end

    subgraph Agents
        R[Router]
        S[Support]
        I[Accounts payable]
        L[Sales]
        AN[Analyst]
    end

    subgraph Governance
        POL[(Policy<br/>versioned)]
        LES[(Lessons)]
        TR[Trust engine<br/>+ circuit breaker]
        SIM[What-if simulator]
    end

    subgraph Core
        LOOP[Agent loop]
        GATE{Policy gate}
        Q[(Review queue<br/>gate + shadow)]
        LED[(Outcome ledger)]
        TRC[(Traces, events)]
    end

    MB & UI & A2A --> AP --> BG --> OR
    MS --> OR
    OR --> R --> S & I & L
    S & I & L & AN --> LOOP
    POL & LES --> LOOP
    LOOP --> GATE
    GATE -- within policy --> SYS[(Client systems)]
    GATE -- risky --> Q
    Q -- approve / edit --> SYS
    Q -- reject / disagree --> LES & TR
    LOOP --> TRC
    OR --> LED
    SIM -. replays .-> TRC
    MCPC --> Q & POL & LED
```

## Code map

| Folder | What lives there |
|---|---|
| `src/opspilot/core/` | Settings, workspaces, storage, the agent loop, tools, approvals, policy, lessons, trust, ledger, simulator, tracing, events |
| `src/opspilot/agents/` | One file per agent: a generic playbook, a tool allow-list and a typed outcome |
| `src/opspilot/integrations/` | Tools grouped by system: helpdesk, ERP, CRM, knowledge base, analytics |
| `src/opspilot/autonomy/` | The inbox pipeline, the autopilot worker, scheduled missions |
| `src/opspilot/protocols/` | A2A server and client, MCP server |
| `src/opspilot/api/` | FastAPI app and routers: operations, governance, business, agency |
| `src/opspilot/web/` | Dashboard on the Tandem design system: CSS tokens and components, ES modules, no build |
| `src/opspilot/demo/` | Client templates (Brightline, Lumen, blank) and the offline replay |

## Workspaces

A workspace is `data/workspaces/<slug>/` holding `workspace.json` (profile, price book, budget,
brand colour), `opspilot.db` and `mailbox/`. The current workspace lives in a context variable:

- API requests set it from the `X-Workspace` header (or `?ws=` for event streams and downloads).
- The autopilot sets it around each job; A2A sets it from the `/w/<slug>/` path.
- Tools, agents, traces and the ledger never take a client argument; they read and write only
  the current workspace's database.

New clients come from a template. `blank` starts with empty systems and every agent in shadow
mode; the demo templates start assisted, with data.

## One message, end to end

```mermaid
sequenceDiagram
    participant M as Mailbox
    participant W as Autopilot
    participant R as Router
    participant S as Support
    participant G as Policy gate
    participant H as Person
    participant LD as Ledger

    M->>W: new .eml in lumen/mailbox
    W->>W: budget guard OK, claim message
    W->>R: classify (prompt = Lumen profile + playbook)
    R-->>W: route = support
    W->>W: open ticket (code, not model)
    W->>S: work ticket (prompt adds Lumen house rules + lessons)
    S->>G: issue_refund $22
    G->>G: under Lumen's $30 assisted limit
    G-->>S: done
    S-->>W: submit_outcome (resolved)
    W->>LD: ticket_resolved, $0.90, 8 min saved
```

If the refund had been $149, the gate would have held it. A person approves it as-is, edits
the amount, or rejects it with a reason; an edit or a reason becomes a lesson.

## The agent loop

`core/runtime.py`, under 200 lines over the Messages API:

- **Prompt per client**: ground rules, the client's profile, the agent's generic playbook, the
  client's house rules and owners, its latest lessons, then the date last so the prefix caches.
- **Typed outcomes**: every run ends with `submit_outcome`, validated by Pydantic.
- **Allow-lists, validation, prechecks**: an agent can only call its tools; arguments are
  validated; business rules run before anything executes or is queued.
- **The gate**: each write tool declares when a person must approve, reading the client's
  published limits and the agent's autonomy level. In shadow mode writes are recorded as
  calibration reviews instead.
- **Budgets and traces**: a step limit per run; every model and tool call is stored with
  tokens, cost and duration.

## Governance

**Policy** (`core/policy.py`): limits (code-enforced), house rules per agent (prompt), owners
(hand-offs). Stored as versions; edit a draft, diff it, simulate it, publish, roll back.

**What-if simulator** (`core/simulator.py`): re-runs the gate on every write action from the
last 30 days under a candidate policy or autonomy setting. Reports what would have run, been
held or only recorded, and how much money would have moved without review. No model calls.

**Narration** (`core/narrate.py`): turns each trace step into the sentence a person would
use ("Found Sofia Ramirez with 1 order", "Refund of $149.00 on O-1003 is waiting for you") with
a state the dashboard can show: done, thought, held, recorded (shadow) or error. `/api/cases`
returns recent messages as cases with their narrated steps, including a run still in progress,
and `/api/agents` gives each agent a live status line.

**Review queue** (`core/approvals.py`): gate reviews (approve, edit then approve, reject) and
shadow reviews (agree, disagree). Approving re-runs the prechecks against current data, then
executes the exact arguments shown, or the reviewer's edited ones.

**Lessons** (`core/lessons.py`): every edit, rejection with a reason and shadow disagreement is
stored and the latest eight active ones go into that agent's prompt. Each can be exported as a
draft eval case.

**Trust** (`core/trust.py`): per agent over 30 days, acceptance (edits count half) and run
failures make a 0-100 score. Promotion is recommended at 90% acceptance with 10 reviewed
decisions (shadow to assisted) and 95% with 20 (assisted to autonomous). Below 80% it
recommends a demotion. Three corrections in the last five decisions trip the circuit breaker,
which demotes the agent at once.

```mermaid
stateDiagram-v2
    [*] --> Shadow: new client
    Shadow --> Assisted: 10+ reviewed, 90%+ agreed
    Assisted --> Autonomous: 20+ reviewed, 95%+ accepted
    Autonomous --> Assisted: circuit breaker or under 80%
    Assisted --> Shadow: circuit breaker or under 80%
```

## Business layer

**Outcome ledger** (`core/ledger.py`): every finished inbox case is classified from its typed
outcome (ticket resolved or assisted, invoice processed, exception caught, duplicate blocked,
lead qualified, nurtured or screened), priced from the client's price book, and stored with its
AI cost (including the router's), desk minutes saved, money protected (overcharges, unreceived
goods, duplicates, held fraud) and pipeline. Monthly summaries, ROI and statements in Markdown
and CSV come from it, and the agency roster rolls it up across clients.

**Budget guard** (`autonomy/autopilot.py`): before working a client, the autopilot checks
today's AI spend against the client's daily budget and pauses that client's autopilot when it's
reached.

## Running on its own

The autopilot ticks every two seconds across all workspaces: budget guard, mailbox, queued and
retry-due messages (bounded concurrency per client), due missions. On start it requeues
anything a crash left half-done; on stop it lets running work finish.

| Mission | Every | Model | What it does |
|---|---|---|---|
| SLA watchdog | 5 min | yes | Overdue tickets get an honest update or an escalation |
| Payment run | 10 min | no | Schedules approved invoices through the same gate as agents |
| Lead follow-up | 15 min | yes | Qualified leads nobody followed up on get a nudge |
| Ops briefing | 1 h | yes | The analyst writes a briefing, including autonomy recommendations |
| Traffic simulator | 2 min | no | Demo only, off by default |

### Demo mode

`OPSPILOT_DEMO=1` (`opspilot serve --demo`) is the public demo (`demo/live.py`). Every model
decision comes from `DemoLLM`, which picks the script matching the message's subject, plays it
one paced turn at a time, and remaps the record ids the script mentions (ticket, invoice,
lead) to the ids the real tools returned, so cases replay cleanly in any order. Messages
nobody scripted are closed with an explanation. When a demo client has nothing in flight, the
autopilot's demo driver sends its next scripted message (every `OPSPILOT_DEMO_GAP` seconds)
and, once all have been seen and `OPSPILOT_DEMO_HOLD` seconds have passed, resets the client:
fresh data, a month of history, the first cases already done. `default_llm()` returns
`DemoLLM` in this mode, model missions don't run, and adding clients is refused, so a public
deployment can never spend tokens.

## Security notes

- Each client's data is in its own SQLite file; requests for an unknown workspace get a 404.
- Inbound text is fenced in tags it can't close early; the prompt says it's data. Money moves
  only through gated tools, so injection can't skip a limit. The eval set includes an injection
  case.
- Unverified vendor bank details always need a person, at every autonomy level.
- The dashboard inserts all server data as text.
- There is no authentication yet: run it locally or behind your own auth proxy.

## Extending it

- **New client:** `opspilot workspace create <slug> --name "..." --template blank`, or *Add a
  client* in the dashboard. Then write its policy and help articles.
- **New template:** a module in `demo/` with a profile, a policy, a seed function and example
  messages; register it in `demo/templates.py`.
- **New tool:** a function `fn(args: Model, ctx)` in `integrations/` decorated with `@tool`;
  for writes, add `risk="write"` and a `needs_approval` rule reading `ctx.policy`.
- **New agent:** `agents/<name>.py` with a generic playbook, an allow-list and an outcome model;
  register it, route to it, and add its outcomes to the ledger's classifier.
- **Real systems:** replace the SQLite-backed tool bodies with API calls (Zendesk, QuickBooks,
  HubSpot...). Agents, gates, trust and billing don't change.
