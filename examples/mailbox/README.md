# Sample mail

Copy any of these into the mailbox folder (`data/mailbox/` by default) while the server runs.
The autopilot picks them up within a couple of seconds and moves them to `processed/`.

```bash
cp examples/mailbox/*.eml examples/mailbox/*.json data/mailbox/
```

`.eml` files are parsed as real email (From, Subject, plain-text body). `.json` files need
`sender`, `subject` and `body`.
