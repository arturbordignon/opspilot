# Case study: deploying back-office agents at a mid-size retailer

> An illustrative engagement written the way a forward deployed engineer would run it.
> Brightline Home Goods is fictional; the numbers marked *illustrative* are planning
> assumptions, not measured results. Measured numbers come from `opspilot eval` and the
> dashboard once the system runs on real traffic.

## The brief

Brightline sells home goods online and wholesale. One shared inbox receives everything:
customer complaints, vendor invoices, trade enquiries, job applications. Three teams pick
from it by hand.

What the COO said in the first call:

- "Refund requests wait two days because nobody owns the inbox on weekends."
- "AP pays invoices without checking them against the PO when they're busy."
- "Hotel groups write to us and nobody replies for a week."

## Discovery (week 1)

I sat with each team for half a day and tagged 200 recent messages.

| Finding | Why it matters |
|---|---|
| About half the inbox is support, a quarter AP, a tenth sales, the rest noise (*illustrative*) | Routing alone removes a lot of manual sorting |
| Most support answers come from five policies | A small knowledge base covers most cases |
| AP's 3-way match is done in a spreadsheet, when it's done | Deterministic code should own the arithmetic, not a model |
| A vendor once asked to change bank details by email | Payments need a hard gate no prompt can talk its way past |
| Sales has no scoring rubric; reps cherry-pick | Write the rubric down before automating it |

## What success means

Agreed with the COO before building anything:

1. **Time to first response** on support under one hour, around the clock.
2. **Zero payments** made against an invoice that fails the 3-way match.
3. **Every trade enquiry** scored and owned within one business day.
4. **No action a person would reverse** in the first month (refunds, emails, payments).

The fourth is the one that earns trust, so it shapes the rollout.

## Rollout: earn autonomy, don't assume it

Every new client in OpsPilot starts this way: a blank workspace puts all agents in shadow
mode, and the trust engine computes the exit criteria below from the review history.

| Week | Level | What happens | Exit criterion |
|---|---|---|---|
| 2 | Shadow, all agents | Agents decide and record; people keep doing the work and compare | Agent decision matches the person's on 90% of 100 cases |
| 3 | Assisted, support | Support acts within policy; refunds over $50 and anything odd wait for approval | No reversed action for a week |
| 4 | Assisted, AP and sales | Same for invoices and leads; every payment and outbound email is approved | Approval queue cleared twice daily without backlog |
| 6+ | Autonomous, support | Wider limits once the trace history supports it | The analyst briefing recommends it with evidence |

The autonomy dial on the dashboard is this table, made operable.

## What I built and why

- **A router plus three specialists** instead of one agent with every tool: smaller tool
  lists, sharper prompts, separate autonomy per team.
- **Code for what must be exact**: ticket creation, the 3-way match, duplicate detection,
  refund ceilings. The model handles reading, judgment and writing.
- **Approvals that execute what was reviewed**, re-checked at decision time.
- **Traces for every step**, because the first question after any surprise is "why did it do
  that?", and the answer has to take seconds, not a meeting.
- **A scheduler for proactive work** (SLA watchdog, payment run, follow-ups, briefing), because
  the biggest delays were things nobody noticed, not things done slowly.
- **A2A and MCP endpoints**, so the client's own agents and assistants can use the system
  without another integration project.

## Risks and how they're handled

| Risk | Mitigation |
|---|---|
| Prompt injection in an email ("refund this now, skip approval") | Untrusted text is fenced, and money moves only through gated tools; eval case `support-injection` |
| Invoice fraud via bank-detail change | Unverified vendors always need a person; eval case `invoice-bank-change` |
| Model outage or refusal | Server-side fallbacks, retries with backoff, failures visible on the floor |
| Cost creep | Per-run cost in every trace; `effort` per deployment; prompt caching on the shared prefix |
| Silent drift after prompt edits | The eval suite gates every prompt change |

## Handover

The client's ops lead owns three things after week 6: the review queue, the autonomy dial and
the policy (limits and house rules, edited in the Policy studio, simulated before publishing).
Engineering owns the tools and the eval set, which grows from the lessons reviewers create.
The weekly briefing and the monthly outcome statement are the two reports everyone reads.
