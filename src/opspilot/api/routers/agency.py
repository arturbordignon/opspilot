"""The agency view: every client at once, and onboarding new ones."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from opspilot.api.deps import guard
from opspilot.core import db, ledger, state, trust, workspace
from opspilot.demo import live, templates

router = APIRouter(prefix="/api", tags=["agency"])


@router.get("/workspaces")
def list_workspaces() -> list[dict]:
    out = []
    for slug in workspace.list_slugs():
        p = workspace.profile(slug)
        out.append({"slug": slug, "name": p.name, "industry": p.industry, "accent": p.accent})
    return out


@router.get("/templates")
def list_templates() -> list[dict]:
    return [{"key": t.key, "title": t.title} for t in templates.TEMPLATES.values()]


class NewClient(BaseModel):
    slug: str
    name: str
    template: str = "blank"
    industry: str = ""
    description: str = ""
    signoff: str = ""


@router.post("/workspaces", status_code=201)
def create_client(req: NewClient) -> dict:
    if live.enabled():
        raise HTTPException(403, "Adding clients is off in the public demo. Run OpsPilot yourself to add your own.")
    profile = guard(templates.create_workspace, req.slug, req.template, name=req.name, industry=req.industry,
                    description=req.description, signoff=req.signoff)
    return profile.model_dump()


def _health(pending: int, failures: int, budget_hit: bool, breaker: bool) -> tuple[str, str]:
    if budget_hit or breaker or failures >= 3:
        why = "budget reached" if budget_hit else "circuit breaker tripped" if breaker else f"{failures} failures today"
        return "attention", why
    if pending >= 5:
        return "waiting", f"{pending} decisions waiting"
    return "healthy", "running normally"


@router.get("/agency")
def agency(month: str | None = None) -> dict:
    """One row per client: this month's money, trust, workload and health."""
    rows = []
    for slug in workspace.list_slugs():
        with workspace.use(slug):
            p = workspace.profile()
            s = ledger.summary(month)
            agents = trust.all_agents()
            scores = [a["score"] for a in agents if a["score"] is not None]
            pending = db.query_one("SELECT COUNT(*) AS n FROM approvals WHERE status = 'pending'")["n"]
            failures = db.query_one("SELECT COUNT(*) AS n FROM runs WHERE status IN ('failed', 'refused') "
                                    "AND started_at >= date('now')")["n"]
            spent = db.query_one(
                "SELECT COALESCE(SUM(cost_usd), 0) AS c FROM runs WHERE started_at >= date('now')")["c"]
            budget_hit = p.daily_budget_usd > 0 and spent >= p.daily_budget_usd
            breaker = any(a["breaker"] for a in agents)
            health, why = _health(pending, failures, budget_hit, breaker)
            rows.append({
                "slug": slug, "name": p.name, "industry": p.industry, "accent": p.accent,
                "autopilot": state.autopilot_enabled(), "autonomy": state.snapshot()["autonomy"],
                "trust": round(sum(scores) / len(scores)) if scores else None,
                "pending": pending, "health": health, "health_reason": why,
                "spent_today": round(spent, 4), "daily_budget": p.daily_budget_usd,
                **{k: s[k] for k in ("outcomes", "billed_usd", "ai_cost_usd", "margin_usd", "margin_pct",
                                     "hours_saved", "money_protected_usd", "pipeline_usd", "value_usd", "roi")},
            })
    totals = {k: round(sum(r[k] or 0 for r in rows), 2) for k in
              ("outcomes", "billed_usd", "ai_cost_usd", "margin_usd", "hours_saved", "money_protected_usd",
               "pipeline_usd", "value_usd")}
    totals["margin_pct"] = round(totals["margin_usd"] / totals["billed_usd"], 3) if totals["billed_usd"] else None
    return {"month": ledger.month_bounds(month)[0], "clients": rows, "totals": totals}
