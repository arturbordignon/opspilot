# Contributing to OpsPilot

Thanks for taking the time. OpsPilot is a small codebase on purpose: a hand-written agent loop,
plain SQLite, a dashboard without a build step. Contributions that keep it that way are the
easiest to accept.

Good places to start:

- **Bugs** you can reproduce, ideally in demo mode or with a failing test.
- **Eval cases** for situations the agents get wrong (see [Add an eval case](#add-an-eval-case)).
- **Client templates** for a new kind of business: dental clinics, property management,
  logistics.
- **Connectors** that replace a simulated system with a real one (IMAP, Shopify, Zendesk, Xero).
- **Docs**: anything that confused you is worth fixing.

For anything larger than a bug fix, open an issue first and describe the change, so we can
agree on the approach before you spend the time.

## Ground rules

- **Fictional data only.** Fixtures, tests, screenshots and examples use made-up people and
  businesses, with `example.com` or `.example` addresses. Never commit real customer data, real
  invoices or real email threads, even redacted ones.
- **No secrets.** API keys go in `.env` or your shell, both ignored. If you commit one by
  mistake, revoke it first, then tell us.
- **Limits live in code, not prompts.** Anything about money or risk is enforced by a tool's
  `needs_approval` or `precheck`, reading the client's policy. Prompts explain; code decides.
- **Business rules are per client.** Thresholds, house rules and owners belong in the client's
  policy (`core/policy.py`), not in constants or environment variables.
- **Untrusted text stays text.** Email bodies, subjects and senders are wrapped by
  `orchestrator.render()` for the model and inserted as text in the dashboard (the `h()`
  helper), never as HTML.

## Set up

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/) (plain `pip` works too).
Node is only used to syntax-check the dashboard's JavaScript.

```bash
git clone https://github.com/arturbordignon/opspilot.git
cd opspilot
make install            # uv venv && uv pip install -e ".[dev]"
.venv/bin/opspilot serve --demo
```

Open http://127.0.0.1:8000. Demo mode runs the whole product with scripted model decisions,
so you don't need an API key to work on most of it.

## Before you open a pull request

```bash
make check              # ruff, the offline test suite, and node --check on the dashboard
```

CI runs the same checks on Python 3.11, 3.12 and 3.13. Every test runs offline in a throwaway
data folder; none of them calls a model.

**Live evals cost money, so they are not required.** If your change touches prompts, agent
playbooks, tools or the router, say so in the pull request. If you have your own Claude
credentials, run the cases it affects and paste the result:

```bash
ant auth login          # or: export ANTHROPIC_API_KEY=...
.venv/bin/opspilot eval --only support-damaged-small invoice-price-variance
```

## How the code is organised

[docs/architecture.md](docs/architecture.md) walks through one message end to end and has a
code map. In short: `core/` is the agent loop and everything that governs it, `integrations/`
holds the tools, `agents/` the playbooks, `autonomy/` the worker and missions, `protocols/` A2A
and MCP, `api/` the HTTP routes, `web/` the dashboard and `demo/` the templates and demo mode.

## Common changes

### Add a tool

1. Write it in the matching module under `src/opspilot/integrations/`: a Pydantic model for
   its input and a function decorated with `@tool(name, description, ...)`. Mark anything that
   changes data `risk="write"`.
2. If it moves money or contacts someone, give it a `needs_approval` rule that reads
   `ctx.policy.limits` and `ctx.autonomy`, and a `precheck` for calls that are never valid.
   In shadow mode, write tools are recorded instead of run, with no extra code.
3. Add the tool's name to the `tools=` allow-list of each agent that may use it
   (`src/opspilot/agents/`).
4. Add a sentence for it to `DONE` (and `HELD` if it can wait for approval) in
   `core/narrate.py`, so the dashboard can say what the agent did.
5. Test it in `tests/test_tools.py`: the happy path, the approval rule and the precheck.

### Change an agent

Playbooks are in `src/opspilot/agents/`. They are generic on purpose: they refer to the
client through `{o.*}` (profile) and `{limits.*}` (policy) instead of naming a business. Keep
instructions short and specific, put rules that must hold in code, and add or update an eval
case that shows the behaviour you want.

### Add a client template

Templates live in `src/opspilot/demo/templates.py`, with their data in their own module (see
`brightline.py` and `lumen.py`): a profile, a policy, a function that seeds the client's
systems, and example messages. Scripted turns are optional; add them if the template should
also run in demo mode. New real clients start in shadow mode.

### Add an eval case

Cases are in `evals/cases.json`. Each has an `id`, `title`, `sender`, `subject`, `body` and an
`expect` block, graded without a model as judge:

| Key | Checks |
|---|---|
| `route` | which agent the router chose (`other` closes it) |
| `outcome` | fields of the agent's typed outcome; a list means any of these values |
| `must_call`, `must_not_call` | tools the run did or didn't use |
| `approval_tools` | tools that must have been held for a person |
| `sql` | queries on the client's data after the run, with the expected value |

A good case comes from a real failure: describe what went wrong in the pull request.

### Change the dashboard

The dashboard is plain ES modules and CSS with no build step, on the Tandem design system
([docs/design-system.md](docs/design-system.md), live at `/styleguide`).

- Use the role tokens in `css/tokens.css` (`--surface`, `--text-muted`, `--accent`, and so on),
  never raw colours, so light and dark mode both work.
- Build DOM with the `h()` helper in `js/lib/dom.js`; never assign untrusted text to
  `innerHTML`.
- Check your change in light and dark mode, at desktop width and at 375 px, with no sideways
  scrolling.
- Add new components to the style guide and the design-system doc.
- Include before and after screenshots in the pull request.

## Commits and pull requests

- Keep commits small and about one thing, with a subject in the imperative mood under 72
  characters ("Hold payments to unverified vendors", not "fixed bug"). Use the body for why.
- One topic per pull request. Refactors and behaviour changes go in separate pull requests.
- Update the docs and the README in the same pull request when behaviour changes.
- Fill in the pull request template; it is short.

## Reporting security issues

Please don't open a public issue. See [SECURITY.md](SECURITY.md).

## Code of conduct

This project follows the [code of conduct](CODE_OF_CONDUCT.md). By taking part you agree to
it.

## License

By contributing, you agree that your contributions are licensed under the project's
[MIT License](LICENSE).
