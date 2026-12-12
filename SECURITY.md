# Security policy

OpsPilot lets AI agents act on a business's systems: refund orders, schedule payments, send
email. Weaknesses in how those actions are gated matter, and reports are very welcome.

## Reporting a vulnerability

Please **don't open a public issue**. Use GitHub's private reporting instead: on the
repository's **Security** tab, choose **Report a vulnerability**. Include what you found, how
to reproduce it (ideally in demo mode, `opspilot serve --demo`), and what an attacker could do
with it.

You can expect an acknowledgement within a few days. Once a fix is ready, it is released and
the advisory is published, crediting you if you'd like.

## What counts

Especially interesting:

- **Getting past a gate**: making an agent issue a refund, schedule a payment, change vendor
  bank details or email someone outside the rules in the client's policy, including through
  prompt injection in an email, invoice or A2A message.
- **Crossing clients**: reading or changing one client workspace's data from another.
- **Shadow mode leaks**: a write tool actually running while its agent is in shadow mode.
- **Spending in demo mode**: any way to make a public demo deployment call a model.
- **Injection** into the dashboard (HTML or script from message content), the database, or
  files in the mailbox folder.

Out of scope: the fictional demo data itself, denial of service through sheer volume on a
self-hosted instance, and issues that need an attacker to already control the server.

## Supported versions

Fixes land on the `main` branch. There are no separately maintained release branches yet.

## Running it safely

OpsPilot has no built-in login yet. Run it on a private network or behind your own
authentication, and keep `ANTHROPIC_API_KEY` out of the repository and out of logs. The public
demo mode is designed to be exposed: it never calls a model and resets its data regularly.
