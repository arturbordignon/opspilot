"""Client templates: a starting business for a new workspace.

A template bundles a profile, a policy (limits, house rules, owners), seed data for the
client's systems, example messages, and optionally scripted agent turns for the offline demo.
`blank` is what an agency uses for a real client: an empty set of systems with generic help
articles, to be filled from the client's own policies during onboarding.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field

from opspilot.core import db, policy, state, workspace
from opspilot.core.config import ROOT
from opspilot.core.policy import Policy
from opspilot.demo import brightline, lumen


@dataclass(frozen=True)
class Template:
    key: str
    title: str
    profile: dict
    policy: Policy
    seed: Callable[[sqlite3.Connection], None]
    scenarios: Callable[[], list[dict]]
    scripts: dict[str, list[dict]] = field(default_factory=dict)
    briefing: list[dict] = field(default_factory=list)
    # A real new client starts in shadow mode: agents prove themselves on its data first.
    start_autonomy: str = "assisted"
    # Demo only: a month of review history, earlier lessons and current autonomy levels.
    history: dict[str, dict] = field(default_factory=dict)
    lessons: list[tuple[str, str, str, str]] = field(default_factory=list)
    demo_autonomy: dict[str, str] = field(default_factory=dict)


def _brightline_scenarios() -> list[dict]:
    path = ROOT / "evals" / "cases.json"
    return json.loads(path.read_text()) if path.exists() else []


BLANK_KB = [
    ("KB-01", "Returns and refunds", "Describe the return window, refund method and exceptions here.",
     "returns,refund"),
    ("KB-02", "Shipping", "Describe shipping times, carriers and what to do about late parcels.", "shipping,delivery"),
]


def _seed_blank(conn: sqlite3.Connection) -> None:
    conn.executemany("INSERT INTO kb_articles VALUES (?,?,?,?)", BLANK_KB)


TEMPLATES: dict[str, Template] = {t.key: t for t in (
    Template("brightline", "Home goods retailer (demo data)", brightline.PROFILE, brightline.POLICY,
             brightline.seed, _brightline_scenarios, brightline.SCRIPTS, brightline.BRIEFING,
             history=brightline.HISTORY, lessons=brightline.LESSONS),
    Template("lumen", "Coffee roaster (demo data)", lumen.PROFILE, lumen.POLICY, lumen.seed,
             lambda: lumen.SCENARIOS, lumen.SCRIPTS, lumen.BRIEFING,
             history=lumen.HISTORY, lessons=lumen.LESSONS, demo_autonomy=lumen.DEMO_AUTONOMY),
    Template("blank", "New client (empty systems)",
             dict(name="New client", industry="", description="", signoff="The team"),
             Policy(), _seed_blank, lambda: [], start_autonomy="shadow"),
)}


def seed_workspace(key: str) -> None:
    """Fill the current workspace's empty database from a template."""
    template = TEMPLATES.get(key, TEMPLATES["blank"])
    with db.connect() as conn:
        if conn.execute("SELECT COUNT(*) FROM kb_articles").fetchone()[0] == 0:
            template.seed(conn)
    policy.seed(template.policy)


def create_workspace(slug: str, template: str = "blank", reset: bool = False, **overrides) -> workspace.Profile:
    if template not in TEMPLATES:
        raise ValueError(f"unknown template '{template}'; choose from {', '.join(TEMPLATES)}")
    if workspace.exists(slug) and not reset:
        raise ValueError(f"workspace '{slug}' already exists")
    base = {**TEMPLATES[template].profile, **{k: v for k, v in overrides.items() if v not in (None, "")}}
    profile = workspace.save_profile(workspace.Profile(slug=slug, template=template, **base))
    with workspace.use(slug):
        db.init_db(reset=True)
        for agent in state.AGENTS_WITH_AUTONOMY:
            state.put(f"autonomy.{agent}", TEMPLATES[template].start_autonomy)
    return profile


def scenarios(slug: str | None = None) -> list[dict]:
    return TEMPLATES.get(workspace.profile(slug).template, TEMPLATES["blank"]).scenarios()


DEMO_WORKSPACES = {"brightline": "brightline", "lumen": "lumen"}


def ensure_demo_workspaces() -> None:
    """Create the demo clients on first start, so a fresh install has something to show."""
    for slug, template in DEMO_WORKSPACES.items():
        if not workspace.exists(slug):
            create_workspace(slug, template)
