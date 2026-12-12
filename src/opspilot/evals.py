"""Scenario evals: run every case in evals/cases.json against the live model and grade it.

Grading is deterministic (no LLM judge): routing, typed outcome fields, which tools were and
were not called, which actions were held for approval, and the final state of the database.
Each case runs in its own process, on a fresh client workspace created from the template.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from opspilot.core.config import ROOT

CASES_PATH = ROOT / "evals" / "cases.json"
REPORTS = ROOT / "evals" / "reports"


def load_cases() -> list[dict[str, Any]]:
    return json.loads(CASES_PATH.read_text())


def _matches(actual: Any, expected: Any) -> bool:
    return actual in expected if isinstance(expected, list) else actual == expected


def grade(case: dict[str, Any], result: dict[str, Any]) -> list[str]:
    """Return the list of failed checks (empty means pass)."""
    from opspilot.core import db

    expect, failures = case["expect"], []
    if result.get("route") != expect["route"]:
        failures.append(f"route: got {result.get('route')!r}, want {expect['route']!r}")
        return failures
    if expect["route"] == "other":
        return failures
    if result.get("status") != "completed":
        return failures + [f"run status {result.get('status')}: {result.get('error')}"]

    outcome = result.get("outcome") or {}
    for key, want in expect.get("outcome", {}).items():
        if not _matches(outcome.get(key), want):
            failures.append(f"outcome.{key}: got {outcome.get(key)!r}, want {want!r}")

    steps = db.query("SELECT kind, name FROM steps WHERE run_id = ?", (result["run_id"],))
    called = {s["name"] for s in steps if s["kind"] in ("tool", "approval")}
    for name in expect.get("must_call", []):
        if name not in called:
            failures.append(f"never called {name}")
    for name in expect.get("must_not_call", []):
        if name in called:
            failures.append(f"called forbidden {name}")
    gated = {a["tool"] for a in db.query("SELECT tool FROM approvals WHERE run_id = ?", (result["run_id"],))}
    for name in expect.get("approval_tools", []):
        if name not in gated:
            failures.append(f"{name} was not sent for approval")
    for check in expect.get("sql", []):
        row = db.query_one(check["q"])
        value = next(iter(row.values())) if row else None
        if value != check["eq"]:
            failures.append(f"sql {check['q']!r}: got {value!r}, want {check['eq']!r}")
    return failures


def run_case(case: dict[str, Any]) -> dict[str, Any]:
    slug, template = case.get("workspace", "brightline"), case.get("template", "brightline")
    with tempfile.TemporaryDirectory() as tmp:
        # A throwaway data folder with a fresh client, so every case starts clean.
        os.environ["OPSPILOT_DATA"] = tmp
        from opspilot.autonomy import orchestrator
        from opspilot.core import db, workspace
        from opspilot.demo.templates import create_workspace

        create_workspace(slug, template)
        with workspace.use(slug):
            started = time.monotonic()
            inbound_id = orchestrator.submit(case["sender"], case["subject"], case["body"])
            try:
                result = orchestrator.process(inbound_id)
            except Exception as exc:  # noqa: BLE001
                result = {"status": "failed", "error": str(exc)}
            failures = grade(case, result)
            cost = db.query_one("SELECT COALESCE(SUM(cost_usd), 0) AS c FROM runs")["c"]
        return {
            "id": case["id"], "passed": not failures, "failures": failures,
            "route": result.get("route"), "outcome": result.get("outcome"),
            "cost_usd": round(cost, 4), "seconds": round(time.monotonic() - started, 1),
        }


def run(only: list[str] | None = None, workers: int = 4) -> dict[str, Any]:
    cases = [c for c in load_cases() if not only or c["id"] in only]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_case, cases))
    passed = sum(r["passed"] for r in results)
    summary = {
        "passed": passed, "total": len(results),
        "pass_rate": round(passed / len(results), 3) if results else 0,
        "cost_usd": round(sum(r["cost_usd"] for r in results), 4),
        "avg_seconds": round(sum(r["seconds"] for r in results) / max(len(results), 1), 1),
        "results": results,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (REPORTS / f"eval-{stamp}.json").write_text(json.dumps(summary, indent=2))
    (REPORTS / f"eval-{stamp}.md").write_text(to_markdown(summary))
    return summary


def to_markdown(summary: dict[str, Any]) -> str:
    lines = [
        f"# Eval report: {summary['passed']}/{summary['total']} passed "
        f"({summary['pass_rate']:.0%})",
        "",
        f"Total cost ${summary['cost_usd']:.4f}, average {summary['avg_seconds']}s per case.",
        "",
        "| Case | Result | Route | Cost | Time | Failures |",
        "|---|---|---|---|---|---|",
    ]
    for r in summary["results"]:
        lines.append(
            f"| {r['id']} | {'pass' if r['passed'] else 'FAIL'} | {r['route']} | "
            f"${r['cost_usd']:.4f} | {r['seconds']}s | {'; '.join(r['failures'])} |"
        )
    return "\n".join(lines) + "\n"
