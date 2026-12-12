# Product: who pays for OpsPilot, and why

> Positioning and business model for OpsPilot as a product. Prices and margins below are
> illustrative planning numbers, not market data.

## The problem with "AI agents" for small and mid-size businesses

Owners have heard agents can answer customers, process invoices and chase leads. What stops
them is not the model. It's four questions nobody answers well:

1. **Will it do something stupid with my money?** A refund to the wrong person, a payment to a
   fraudster's new bank account.
2. **Can I change how it behaves without hiring a developer?** Their refund rule changes at
   Christmas.
3. **Is it getting better or worse?** And when it's wrong, does it learn?
4. **Is it worth what I'm paying?** In their numbers, not the vendor's.

Agencies and freelancers who build agents for these businesses hit the same wall from the
other side: every client is a custom build, nothing proves value, and they bill hours, not
results.

## What OpsPilot is

**The operating system for an agency that runs back-office agents for many clients.** Deploy
one set of agents, give each client its own isolated workspace and policy, prove safety on the
client's own data before acting, and bill per outcome.

| The question | How OpsPilot answers it |
|---|---|
| Will it do something stupid with my money? | Limits enforced in code, not prompts. Risky actions wait for a person, who can edit them before approving. Unverified vendors are always held. A circuit breaker demotes an agent that people keep correcting, and a budget guard pauses a client that blows its daily AI spend. |
| Can I change how it behaves? | Policy studio: limits and house rules in plain language, versioned, with a diff and a what-if replay of the last 30 days before publishing. |
| Is it getting better? | Every rejection, edit and shadow disagreement becomes a lesson the agent reads on every case, and can be exported as a regression test. Trust scores move with the evidence. |
| Is it worth it? | An outcome ledger prices every closed case, sets it against AI cost and against value delivered: hours saved, money protected, pipeline created. A monthly statement per client. |

## Who uses it

- **The agency owner** runs the roster: which client needs attention, margins per client,
  statements to send. Onboards a new client in a minute, starting in shadow mode.
- **The client's operations lead** clears the "Needs you" queue, edits policy, raises autonomy
  when the trust score says so.
- **The client's partners' agents** hand work to the client's back office over A2A.
- **The owner's AI assistant** (Claude, over MCP) answers "what's waiting for me?" and approves
  a refund with a smaller amount from chat.

## How the money works

### Pricing models an agency can sell

1. **Per outcome** (built in). The client pays per closed case: a resolved ticket, a processed
   invoice, an overcharge caught, a qualified lead. Prices live in each client's price book. This
   aligns everyone: the agency earns when the agents do useful work, and the client sees the
   receipt.
2. **Platform fee plus outcomes.** A monthly fee per workspace covers setup and the human review
   tooling; outcomes on top.
3. **Managed service.** The agency also staffs the "Needs you" queue for the client, priced per
   decision or as a retainer. The trust engine tells them when that work shrinks.

### Illustrative unit economics

Per-outcome prices in the demo price book: ticket resolved $0.90, invoice processed $1.50,
exception caught $3.00, lead qualified $6.00. A small retailer doing 1,200 tickets, 300
invoices and 80 trade enquiries a month would be billed roughly $1,000 to $1,900: tickets $540 to
$1,080 depending on how many need a person, invoices about $450 to $500, leads $20 to $280
depending on how many qualify. Model cost per case is measured, not assumed: every run records
tokens and dollars, and the margin column on the roster is computed from them. Run the evals
against your model and effort setting to get your own number before quoting.

### Why per-outcome pricing is defensible here

Most agent vendors can't bill per outcome because they can't classify outcomes or show the
receipt. OpsPilot's ledger is built from the same typed outcomes the agents must produce to
finish a case, so the invoice and the audit trail are the same data.

## What makes it different

| Typical approach | OpsPilot |
|---|---|
| Workflow tools (Zapier, n8n) chain steps; judgment is a single LLM node with no memory of corrections | Agents with tools, typed outcomes, approval gates and a learning loop |
| Agent frameworks give you a loop and leave safety, review, pricing and multi-tenancy to you | Those are the product: policy, trust, review, ledger, workspaces |
| Chatbot vendors sell seats or conversations and grade themselves | Per-outcome billing from typed outcomes, with value measured in the client's own numbers |
| Autonomy is a switch | Autonomy is a dial, earned from evidence, simulated before it changes, and lost automatically |

## Roadmap toward a sellable product

1. Real connectors per vertical: Gmail and IMAP, Shopify, Zendesk, QuickBooks and Xero, HubSpot.
2. Authentication with roles: agency admin, client ops lead, reviewer; approvals by role.
3. Client portal: the client's own login to its Home, decisions and statements, in its brand colour.
4. Stripe metering from the outcome ledger, so statements become invoices.
5. More templates: dental clinics, property management, logistics, each with seed policy and
   house rules an agency can start from.
6. WhatsApp as a channel, for markets where customers write there first.
