"""Agent registry. Adding a department means adding a spec here and its tools."""

from __future__ import annotations

from .. import integrations  # noqa: F401  (registers tools)
from .analyst import ANALYST
from .base import AgentSpec
from .invoices import INVOICES
from .leads import LEADS
from .router import ROUTER
from .support import SUPPORT

AGENTS: dict[str, AgentSpec] = {a.name: a for a in (ROUTER, SUPPORT, INVOICES, LEADS, ANALYST)}
