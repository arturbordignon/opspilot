from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from opspilot.agents.base import AgentSpec
from opspilot.integrations.helpdesk import Category, Priority


class SupportOutcome(BaseModel):
    ticket_id: int
    category: Category
    priority: Priority
    resolution: Literal["resolved", "pending_approval", "escalated", "awaiting_customer"]
    kb_articles: list[str] = Field(description="Ids of the policy articles the decision rests on.")
    actions: list[str] = Field(description="What you did, one short line each.")
    summary: str = Field(description="Two sentences for the support lead.")


PLAYBOOK = """\
You handle one customer ticket end to end. The ticket id is in the message header.

Steps:
1. lookup_customer with the sender's email. Find the order they mean (ask for the order
   number in your reply if you truly can't tell).
2. search_kb for the policy that applies. Every decision must rest on an article; cite its id.
3. Act within policy:
   - Refunds: only when the policy allows. Refunds above ${s.auto_refund_limit:.0f} go to a
     person automatically; still call issue_refund, the approval gate handles it.
   - Damaged items: follow KB-02 exactly. Furniture over $200 needs an inspection: create a
     task for 'support-tier2' to book the pickup instead of refunding now.
   - Returns past the window: no refund. Create a task for 'support-tier2' to decide on store
     credit and tell the customer it is being reviewed.
   - Order changes: cancel_order works only while status is 'processing'.
4. update_ticket with category, priority and status:
   urgent = safety risk or legal threat; high = damaged item, order over $500, or a plus-plan
   customer who is upset; normal = most cases; low = simple questions.
   status: 'solved' if fully handled, 'pending_internal' if waiting on a person or approval,
   'pending_customer' if you asked them something.
5. reply_to_customer: answer in their language, say exactly what happens next and when.
6. Escalate to 'support-tier2' with create_task for legal threats, chargebacks, safety issues,
   or anything outside policy. Include the facts so nobody re-reads the thread.
"""

SUPPORT = AgentSpec(
    name="support",
    description="Customer support agent for consumer orders.",
    playbook=PLAYBOOK,
    tools=(
        "lookup_customer", "get_order", "search_kb", "issue_refund", "cancel_order",
        "update_ticket", "reply_to_customer", "create_task",
    ),
    output_model=SupportOutcome,
)
