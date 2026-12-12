"""Command line. Run `opspilot --help` for the list of commands.

Most commands act on one client workspace: pass `-w <slug>` (default: brightline, or the
OPSPILOT_WORKSPACE environment variable).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from opspilot import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="opspilot", description="Autonomous back-office agents for agencies.")
    parser.add_argument("-w", "--workspace", help="client workspace slug")
    parser.add_argument("--version", action="version", version=f"opspilot {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("serve", help="run the dashboard, API, A2A endpoints and the autopilot")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--demo", action="store_true",
                   help="public demo: scripted agents on a loop, no API key, demo clients reset on start")

    sub.add_parser("demo", help="reset the demo clients and replay scripted runs (offline, no API key)")

    p = sub.add_parser("workspace", help="list or create client workspaces")
    p.add_argument("action", choices=["list", "create"])
    p.add_argument("slug", nargs="?")
    p.add_argument("--name")
    p.add_argument("--template", default="blank")
    p.add_argument("--industry", default="")

    p = sub.add_parser("run", help="process one inbound message now")
    p.add_argument("--scenario", help="id of one of the workspace's example messages")
    p.add_argument("--sender")
    p.add_argument("--subject", default="")
    p.add_argument("--body")

    p = sub.add_parser("eval", help="run the scenario evals against the live model")
    p.add_argument("--only", nargs="*", help="case ids to run")
    p.add_argument("--workers", type=int, default=4)

    sub.add_parser("autopilot", help="run the autonomous worker headless (no web UI)")
    sub.add_parser("mcp", help="run the MCP server on stdio (needs the 'mcp' extra)")

    p = sub.add_parser("mission", help="run a scheduled mission now")
    p.add_argument("name")

    sub.add_parser("approvals", help="list decisions waiting for a person")
    for name in ("approve", "reject"):
        p = sub.add_parser(name, help=f"{name} a pending action")
        p.add_argument("approval_id", type=int)
        p.add_argument("--reviewer", default="cli")
        p.add_argument("--note", default="")

    sub.add_parser("trust", help="trust scores and autonomy recommendations")
    sub.add_parser("lessons", help="what the team has taught the agents")

    p = sub.add_parser("statement", help="the month's outcome statement for billing")
    p.add_argument("--month", help="YYYY-MM, default this month")
    p.add_argument("--csv", action="store_true")

    p = sub.add_parser("a2a", help="talk to any A2A v1.0 agent")
    p.add_argument("action", choices=["card", "send"])
    p.add_argument("url", help="agent base URL, e.g. http://localhost:8000/w/lumen")
    p.add_argument("text", nargs="?", default="")
    p.add_argument("--sender", default="")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    from opspilot.core import db, workspace
    from opspilot.demo import templates

    if args.cmd == "serve":
        import uvicorn

        if args.demo:
            os.environ["OPSPILOT_DEMO"] = "1"

        uvicorn.run("opspilot.api.app:app", host=args.host, port=args.port)
        return 0
    if args.cmd == "demo":
        from opspilot.demo.replay import run_demo

        for slug, results in run_demo().items():
            done = ", ".join(f"{r.get('route')}:{r['status']}" for r in results)
            print(f"{slug}: {done}")
        print("Demo clients ready. Run `opspilot serve` and open http://127.0.0.1:8000")
        return 0
    if args.cmd == "workspace":
        if args.action == "list":
            for slug in workspace.list_slugs():
                p = workspace.profile(slug)
                print(f"{slug:16} {p.name}  ({p.industry or p.template})")
        else:
            if not args.slug or not args.name:
                parser.error("workspace create needs a slug and --name")
            p = templates.create_workspace(args.slug, args.template, name=args.name, industry=args.industry)
            print(f"Created {p.slug} from the {p.template} template at {workspace.root(p.slug)}")
        return 0
    if args.cmd == "a2a":
        from opspilot.protocols import a2a_client

        if args.action == "card":
            print(json.dumps(a2a_client.fetch_card(args.url), indent=2))
        else:
            if not args.text:
                parser.error("give the message text")
            print(json.dumps(a2a_client.send_text(args.url, args.text, sender=args.sender), indent=2))
        return 0
    if args.cmd == "mcp":
        from opspilot.protocols.mcp_server import main as mcp_main

        mcp_main()
        return 0
    if args.cmd == "eval":
        from opspilot.evals import run, to_markdown

        summary = run(args.only, args.workers)
        print(to_markdown(summary))
        return 0 if summary["passed"] == summary["total"] else 1
    if args.cmd == "autopilot":
        import time

        from opspilot.autonomy.autopilot import Autopilot

        if not workspace.list_slugs():
            templates.ensure_demo_workspaces()
        pilot = Autopilot()
        pilot.start()
        print(f"Autopilot running for {', '.join(workspace.list_slugs())}. Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pilot.stop()
        return 0

    # Everything below acts on one client.
    slug = args.workspace or workspace.default_slug()
    if not workspace.exists(slug):
        if slug in templates.DEMO_WORKSPACES:
            templates.create_workspace(slug, templates.DEMO_WORKSPACES[slug])
        else:
            parser.error(f"unknown workspace '{slug}'; see `opspilot workspace list`")
    with workspace.use(slug):
        db.init_db()
        return _client_command(parser, args)


def _client_command(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    from opspilot.core import approvals, ledger, lessons, trust

    if args.cmd == "run":
        from opspilot.autonomy import orchestrator
        from opspilot.demo import templates

        if args.scenario:
            case = next((c for c in templates.scenarios() if c["id"] == args.scenario), None)
            if not case:
                parser.error(f"unknown scenario {args.scenario}")
            sender, subject, body = case["sender"], case["subject"], case["body"]
        elif args.sender and args.body:
            sender, subject, body = args.sender, args.subject, args.body
        else:
            parser.error("give --scenario, or --sender and --body")
        print(json.dumps(orchestrator.process(orchestrator.submit(sender, subject, body)), indent=2, default=str))
    elif args.cmd == "mission":
        from opspilot.autonomy import missions

        if args.name not in missions.MISSIONS:
            parser.error(f"unknown mission; choose from {', '.join(missions.MISSIONS)}")
        print(missions.run(args.name))
    elif args.cmd == "approvals":
        for a in approvals.list_approvals("pending"):
            print(f"#{a['id']} [{a['mode']}] {a['agent']}.{a['tool']} {json.dumps(a['args'])}\n    {a['reason']}")
    elif args.cmd in ("approve", "reject"):
        fn = approvals.approve if args.cmd == "approve" else approvals.reject
        print(json.dumps(fn(args.approval_id, args.reviewer, args.note), indent=2, default=str))
    elif args.cmd == "trust":
        for t in trust.all_agents():
            score = "-" if t["score"] is None else t["score"]
            print(f"{t['agent']:9} {t['level']:10} trust {score:>3}  {t['reviewed']} reviewed  "
                  f"next: {t['recommendation'] or 'hold'} ({t['reason']})")
    elif args.cmd == "lessons":
        for x in lessons.list_all():
            flag = "on" if x["active"] else "off"
            print(f"#{x['id']} {x['agent']} [{flag}] when {x['situation']}: {x['correction']}")
    elif args.cmd == "statement":
        print(ledger.statement_csv(args.month) if args.csv else ledger.statement_markdown(args.month))
    return 0


if __name__ == "__main__":
    sys.exit(main())
