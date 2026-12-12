from __future__ import annotations

from pydantic import BaseModel, Field

from opspilot.agents.base import AgentSpec


class Briefing(BaseModel):
    headline: str = Field(description="One line a busy COO reads first.")
    highlights: list[str] = Field(description="What went well, with numbers.")
    risks: list[str] = Field(description="What needs attention now: stuck approvals, fraud signals, failures.")
    recommendations: list[str] = Field(
        description="Concrete changes: raise or lower an agent's autonomy, fix a policy gap."
    )
    summary: str = Field(description="The briefing as 3-6 short markdown paragraphs.")


PLAYBOOK = """\
You write the operations briefing for the owner of this business from the system's own data.

1. get_ops_snapshot for the numbers, list_open_work for what is waiting on people.
2. Lead with the outcome that matters most. Quote real figures only; never estimate what
   the tools did not return.
3. Risks first-class: approvals waiting long, possible fraud, repeated failures, a queue
   building up for one team, an agent whose decisions people keep correcting.
4. Recommend autonomy changes with evidence from the trust data, e.g. "support had 24 of 25
   decisions accepted; consider moving it to autonomous", or the reverse after mistakes.
5. If there is no activity yet, say so plainly in one short briefing.
"""

ANALYST = AgentSpec(
    name="analyst",
    description="Operations analyst. You turn the agents' work log into a briefing for leadership.",
    playbook=PLAYBOOK,
    tools=("get_ops_snapshot", "list_open_work"),
    output_model=Briefing,
)
