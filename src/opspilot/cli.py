"""Command line. Run `opspilot --help` for the list of commands."""

from __future__ import annotations

import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opspilot")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="create the database and load demo data")
    p.add_argument("--reset", action="store_true", help="wipe and re-seed")

    p = sub.add_parser("serve", help="run the API and dashboard")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)

    p = sub.add_parser("run", help="process one inbound message now")
    p.add_argument("--scenario", help="id from evals/cases.json")
    p.add_argument("--sender")
    p.add_argument("--subject", default="")
    p.add_argument("--body")

    sub.add_parser("demo", help="fill the dashboard with scripted runs (offline, no API key)")

    p = sub.add_parser("eval", help="run the scenario evals against the live model")
    p.add_argument("--only", nargs="*", help="case ids to run")
    p.add_argument("--workers", type=int, default=4)

    sub.add_parser("autopilot", help="run the autonomous worker headless (no web UI)")
    sub.add_parser("mcp", help="run the MCP server on stdio (needs the 'mcp' extra)")

    p = sub.add_parser("mission", help="run a scheduled mission now")
    p.add_argument("name")

    p = sub.add_parser("a2a", help="talk to any A2A v1.0 agent")
    p.add_argument("action", choices=["card", "send"])
    p.add_argument("url", help="agent base URL, e.g. http://localhost:8000")
    p.add_argument("text", nargs="?", default="")
    p.add_argument("--sender", default="")

    sub.add_parser("approvals", help="list pending approvals")
    for name in ("approve", "reject"):
        p = sub.add_parser(name, help=f"{name} a pending action")
        p.add_argument("approval_id", type=int)
        p.add_argument("--reviewer", default="cli")
        p.add_argument("--note", default="")

    args = parser.parse_args(argv)
    from opspilot.core import db

    if args.cmd == "init":
        db.init_db(reset=args.reset)
        print(f"Database ready at {db.db_path()}")
    elif args.cmd == "serve":
        import uvicorn

        uvicorn.run("opspilot.api.app:app", host=args.host, port=args.port)
    elif args.cmd == "run":
        from opspilot.autonomy import orchestrator
        from opspilot.evals import load_cases

        db.init_db()
        if args.scenario:
            case = next((c for c in load_cases() if c["id"] == args.scenario), None)
            if not case:
                parser.error(f"unknown scenario {args.scenario}")
            sender, subject, body = case["sender"], case["subject"], case["body"]
        elif args.sender and args.body:
            sender, subject, body = args.sender, args.subject, args.body
        else:
            parser.error("give --scenario, or --sender and --body")
        result = orchestrator.process(orchestrator.submit(sender, subject, body))
        print(json.dumps(result, indent=2, default=str))
    elif args.cmd == "demo":
        from opspilot.demo.replay import run_demo

        for r in run_demo():
            print(f"inbound {r['inbound_id']}: {r.get('route')} -> {r['status']}")
        print("Demo data ready. Pending approvals: `opspilot approvals`, or open the dashboard.")
    elif args.cmd == "eval":
        from opspilot.evals import run, to_markdown

        summary = run(args.only, args.workers)
        print(to_markdown(summary))
        return 0 if summary["passed"] == summary["total"] else 1
    elif args.cmd == "autopilot":
        import time

        from opspilot.autonomy.autopilot import Autopilot

        db.init_db()
        pilot = Autopilot()
        pilot.start()
        print("Autopilot running. Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pilot.stop()
    elif args.cmd == "mcp":
        from opspilot.protocols.mcp_server import main as mcp_main

        mcp_main()
    elif args.cmd == "mission":
        from opspilot.autonomy import missions

        db.init_db()
        if args.name not in missions.MISSIONS:
            parser.error(f"unknown mission; choose from {', '.join(missions.MISSIONS)}")
        print(missions.run(args.name))
    elif args.cmd == "a2a":
        from opspilot.protocols import a2a_client

        if args.action == "card":
            print(json.dumps(a2a_client.fetch_card(args.url), indent=2))
        else:
            if not args.text:
                parser.error("give the message text")
            print(json.dumps(a2a_client.send_text(args.url, args.text, sender=args.sender), indent=2))
    elif args.cmd == "approvals":
        from opspilot.core import approvals

        for a in approvals.list_approvals("pending"):
            print(f"#{a['id']} {a['agent']}.{a['tool']} {json.dumps(a['args'])}\n    {a['reason']}")
    else:
        from opspilot.core import approvals

        fn = approvals.approve if args.cmd == "approve" else approvals.reject
        print(json.dumps(fn(args.approval_id, args.reviewer, args.note), indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
