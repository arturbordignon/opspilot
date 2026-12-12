"""Agent registry. Adding a department means adding a spec here and its tools."""

from __future__ import annotations

from opspilot import integrations  # noqa: F401  (registers tools)
from opspilot.agents.analyst import ANALYST
from opspilot.agents.base import AgentSpec
from opspilot.agents.invoices import INVOICES
from opspilot.agents.leads import LEADS
from opspilot.agents.router import ROUTER
from opspilot.agents.support import SUPPORT

AGENTS: dict[str, AgentSpec] = {a.name: a for a in (ROUTER, SUPPORT, INVOICES, LEADS, ANALYST)}
