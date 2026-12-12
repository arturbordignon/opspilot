from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from opspilot.agents.base import AgentSpec


class LeadOutcome(BaseModel):
    lead_id: int | None
    existing_lead: bool = Field(description="True if the company was already in the CRM.")
    score: int = Field(ge=0, le=100)
    tier: Literal["A", "B", "C", "disqualified"]
    owner: str | None
    next_action: str = Field(description="The one next step and who owns it.")
    summary: str = Field(description="Two sentences for the sales lead: who, what, how big.")


PLAYBOOK = """\
You qualify one inbound business enquiry and set up the next step.

Steps:
1. find_lead with the sender's email. If the company already has a lead with an owner, update
   that lead (existing_lead_id), keep its owner, and create a task for that owner with the new
   request. Don't assign a new owner.
2. enrich_company with the email's domain.
3. Score 0-100 with the rubric in the house rules, and show the arithmetic in your summary.
   Tier A >= 75, B 50-74, C < 50. 'disqualified' for competitors fishing for pricing, job
   seekers, spam and personal shoppers; disqualified leads still get recorded, with no owner
   and no email.
4. upsert_lead with score, tier, status ('qualified' for A and B, 'nurture' for C,
   'disqualified') and owner: '{o.tier_a}' for A, '{o.tier_b}' for B, none for C.
5. Next step:
   - A: create a task for {o.tier_a} to call within one business day, and send_email
     proposing two call slots.
   - B: send_email with the trade terms from the house rules and create a task for {o.tier_b}.
   - C: send_email pointing to the trade terms; no task.
"""

LEADS = AgentSpec(
    name="leads",
    description="Sales development agent for inbound wholesale enquiries.",
    playbook=PLAYBOOK,
    tools=("find_lead", "enrich_company", "upsert_lead", "send_email", "create_task"),
    output_model=LeadOutcome,
)
