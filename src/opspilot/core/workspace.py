"""Workspaces: one client business per workspace, fully isolated.

Each workspace is a folder holding the client's profile (`workspace.json`), its own SQLite
database and its own mailbox. Nothing is shared between clients but the code, which is the
isolation story an agency can put in a contract.

The current workspace travels in a context variable. Code that runs for a client (a request,
an autopilot job, a mission) wraps itself in `use(slug)`; everything below it (tools, agents,
traces) reads and writes only that client's data.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from opspilot.core.config import get_settings

_current: ContextVar[str | None] = ContextVar("opspilot_workspace", default=None)
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")

# What each outcome is billed at, and the desk time it replaces. Agencies tune both per client.
DEFAULT_PRICE_BOOK = {
    "ticket_resolved": 0.90, "ticket_assisted": 0.45,
    "invoice_processed": 1.50, "invoice_exception": 3.00, "duplicate_blocked": 3.00,
    "lead_qualified": 6.00, "lead_nurtured": 1.00, "lead_screened": 0.25,
}
DEFAULT_MINUTES = {
    "ticket_resolved": 8, "ticket_assisted": 4,
    "invoice_processed": 15, "invoice_exception": 20, "duplicate_blocked": 15,
    "lead_qualified": 12, "lead_nurtured": 6, "lead_screened": 3,
}


class Profile(BaseModel):
    slug: str
    name: str
    industry: str = ""
    description: str = Field("", description="What the business does, in two sentences. Agents read this.")
    signoff: str = "The team"
    template: str = "blank"
    hourly_rate: float = Field(30.0, description="Loaded cost of an hour of desk work, for value reports.")
    daily_budget_usd: float = Field(25.0, description="AI spend per day before the autopilot pauses itself.")
    price_book: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_PRICE_BOOK))
    minutes_saved: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_MINUTES))
    deal_value: dict[str, float] = Field(default_factory=lambda: {"A": 25000.0, "B": 6000.0})
    accent: str = Field("#23408e", description="Brand colour for the client's portal.")
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


def default_slug() -> str:
    return os.environ.get("OPSPILOT_WORKSPACE", "brightline")


def current() -> str:
    return _current.get() or default_slug()


@contextmanager
def use(slug: str) -> Iterator[str]:
    token = _current.set(slug)
    try:
        yield slug
    finally:
        _current.reset(token)


def root(slug: str | None = None) -> Path:
    return get_settings().data_dir / "workspaces" / (slug or current())


def db_path(slug: str | None = None) -> Path:
    return root(slug) / "opspilot.db"


def mailbox_dir(slug: str | None = None) -> Path:
    return root(slug) / "mailbox"


def exists(slug: str) -> bool:
    return (root(slug) / "workspace.json").exists()


def list_slugs() -> list[str]:
    base = get_settings().data_dir / "workspaces"
    if not base.exists():
        return []
    return sorted(p.name for p in base.iterdir() if (p / "workspace.json").exists())


def profile(slug: str | None = None) -> Profile:
    path = root(slug) / "workspace.json"
    if not path.exists():
        raise LookupError(f"workspace '{slug or current()}' does not exist")
    return Profile.model_validate_json(path.read_text())


def save_profile(p: Profile) -> Profile:
    if not SLUG.match(p.slug):
        raise ValueError("slug must be 2-40 lowercase letters, digits or dashes")
    folder = root(p.slug)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "workspace.json").write_text(json.dumps(p.model_dump(), indent=2))
    return p
