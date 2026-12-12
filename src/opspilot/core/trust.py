"""Trust engine: autonomy is earned from evidence, and lost automatically.

For each agent it reads the decisions people made about its work (approvals accepted, edited
or rejected; shadow decisions agreed or disagreed) and how its runs ended. From that it scores
trust, recommends a level, and trips a circuit breaker that demotes the agent when people
keep correcting it.
"""

from __future__ import annotations

from opspilot.core import db, events, state

WINDOW_DAYS = 30
MIN_DECISIONS = {"assisted": 10, "autonomous": 20}
PROMOTE_AT = {"assisted": 0.90, "autonomous": 0.95}
DEMOTE_BELOW = 0.80
BREAKER_WINDOW, BREAKER_TRIPS = 5, 3
NEGATIVE = ("rejected", "disagreed")


def _decisions(agent: str, limit: int | None = None) -> list[dict]:
    sql = ("SELECT status, mode, original_args FROM approvals WHERE agent = ? AND status != 'pending' "
           "AND julianday(decided_at) >= julianday('now', ?) ORDER BY decided_at DESC, id DESC")
    rows = db.query(sql + (f" LIMIT {int(limit)}" if limit else ""), (agent, f"-{WINDOW_DAYS} days"))
    return rows


def agent_trust(agent: str) -> dict:
    decisions = _decisions(agent)
    accepted = sum(1 for d in decisions if d["status"] in ("executed", "failed", "agreed") and not d["original_args"])
    edited = sum(1 for d in decisions if d["original_args"])
    negative = sum(1 for d in decisions if d["status"] in NEGATIVE)
    reviewed = accepted + edited + negative
    runs = db.query_one(
        "SELECT COUNT(*) AS n, SUM(status = 'completed') AS ok, SUM(status IN ('failed', 'refused')) AS bad "
        "FROM runs WHERE agent = ? AND julianday(started_at) >= julianday('now', ?)", (agent, f"-{WINDOW_DAYS} days"))
    n_runs, failed = runs["n"] or 0, runs["bad"] or 0

    # An edit is half a correction: the agent had the right idea, a person fixed the details.
    acceptance = (accepted + 0.5 * edited) / reviewed if reviewed else None
    failure_rate = failed / n_runs if n_runs else 0.0
    score = round(100 * (0.75 * acceptance + 0.25 * (1 - failure_rate))) if acceptance is not None else None
    level = state.autonomy(agent)
    return {
        "agent": agent, "level": level, "score": score, "acceptance": acceptance,
        "reviewed": reviewed, "accepted": accepted, "edited": edited, "corrected": negative,
        "runs": n_runs, "failure_rate": round(failure_rate, 3),
        "breaker": state.get(f"breaker.{agent}"),
        **_recommend(level, acceptance, reviewed, failure_rate),
    }


def _recommend(level: str, acceptance: float | None, reviewed: int, failure_rate: float) -> dict:
    ladder = ["shadow", "assisted", "autonomous"]
    if acceptance is not None and reviewed >= 5 and acceptance < DEMOTE_BELOW and level != "shadow":
        down = ladder[ladder.index(level) - 1]
        return {"recommendation": down, "reason": f"Only {acceptance:.0%} of its decisions were accepted."}
    if level == "autonomous":
        return {"recommendation": None, "reason": "At the highest level. Watch the corrections."}
    target = ladder[ladder.index(level) + 1]
    need = MIN_DECISIONS[target]
    if reviewed < need:
        left = need - reviewed
        return {"recommendation": None,
                "reason": f"{left} more reviewed decision{'s' if left != 1 else ''} before it can move to {target}."}
    if acceptance >= PROMOTE_AT[target] and failure_rate < 0.05:
        return {"recommendation": target,
                "reason": f"{acceptance:.0%} of {reviewed} decisions accepted and {failure_rate:.0%} failures."}
    return {"recommendation": None,
            "reason": f"Needs {PROMOTE_AT[target]:.0%} accepted to move to {target}; it has {acceptance:.0%}."}


def all_agents() -> list[dict]:
    return [agent_trust(a) for a in state.AGENTS_WITH_AUTONOMY]


def check_circuit_breaker(agent: str) -> bool:
    """Demote an agent one level when most of its latest decisions were corrected."""
    if agent not in state.AGENTS_WITH_AUTONOMY:
        return False
    recent = _decisions(agent, BREAKER_WINDOW)
    bad = sum(1 for d in recent if d["status"] in NEGATIVE)
    level = state.autonomy(agent)
    if bad < BREAKER_TRIPS or level == "shadow":
        return False
    down = "assisted" if level == "autonomous" else "shadow"
    reason = f"{bad} of its last {len(recent)} decisions were corrected"
    state.put(f"breaker.{agent}", {"from": level, "to": down, "reason": reason})
    state.set_autonomy(agent, down)  # type: ignore[arg-type]
    events.emit("breaker", f"circuit breaker: moved to {down} because {reason}", agent=agent, level="error")
    db.audit("system", "breaker.tripped", {"agent": agent, "from": level, "to": down, "reason": reason})
    return True
