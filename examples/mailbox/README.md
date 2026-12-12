# Sample mail

Each client has its own mailbox folder: `data/workspaces/<client>/mailbox/`. Copy any of these
into Brightline's while the server runs; the autopilot picks them up within a couple of seconds
and moves them to `processed/`.

```bash
cp examples/mailbox/*.eml examples/mailbox/*.json data/workspaces/brightline/mailbox/
```

`.eml` files are parsed as real email (From, Subject, plain-text body). `.json` files need
`sender`, `subject` and `body`. The Connect view shows each client's exact path.
