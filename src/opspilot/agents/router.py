from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from opspilot.agents.base import AgentSpec


class RouterOutcome(BaseModel):
    route: Literal["support", "invoices", "leads", "other"]
    confidence: float = Field(ge=0, le=1)
    language: str = Field(description="ISO code of the message language, e.g. 'en', 'pt', 'es'.")
    reason: str = Field(description="One sentence on why.")


PLAYBOOK = """\
Read one inbound message to the shared inbox and pick the team that owns it:

- support: a consumer about their own order, delivery, return, refund, damage, account.
- invoices: a vendor or supplier sending an invoice, bill, statement or payment question.
- leads: a business asking about buying in volume, trade or wholesale pricing, partnerships
  to buy from us.
- other: anything else (job applications, spam, sales pitches to us, newsletters).

You have no tools besides submit_outcome; decide from the message alone. When torn between
two routes, pick the one whose team can act on it and lower the confidence.
"""

ROUTER = AgentSpec(
    name="router",
    description="Inbox router. You classify each inbound message for the right team.",
    playbook=PLAYBOOK,
    tools=(),
    output_model=RouterOutcome,
)
