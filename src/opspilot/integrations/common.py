"""Tools shared by every agent: outbound email and hand-offs to people."""

from __future__ import annotations

from pydantic import BaseModel, Field

from opspilot.core import db
from opspilot.core.tools import ToolContext, tool


class SendEmail(BaseModel):
    to: str = Field(description="Recipient email address.")
    subject: str
    body: str = Field(description="Plain-text body, signed as the Brightline team.")
    related: str = Field("", description="Record this email is about, e.g. 'lead:12' or 'invoice:4'.")


@tool(
    "send_email",
    """Send an email to an external party (vendor, sales lead). Unless the agent runs
    autonomously, a person reviews it before it leaves and the call returns a pending approval.""",
    risk="write",
    needs_approval=lambda _args, ctx: None if ctx.autonomous else "External emails are reviewed before sending.",
)
def send_email(args: SendEmail, ctx: ToolContext) -> dict:
    email_id = db.execute(
        "INSERT INTO outbox (to_addr, subject, body, status, related) VALUES (?,?,?,?,?)",
        (args.to, args.subject, args.body, "sent", args.related),
    )
    db.audit(ctx.actor, "email.sent", {"email_id": email_id, "to": args.to, "run_id": ctx.run_id})
    return {"email_id": email_id, "status": "sent"}


class CreateTask(BaseModel):
    title: str = Field(description="Short imperative title, e.g. 'Call Greenleaf about trade pricing'.")
    detail: str = Field(description="Everything the person needs, so they don't have to re-read the thread.")
    assignee: str = Field(description="Team or person: 'support-tier2', 'ap-team', 'jordan.lee', 'sam.rivera'.")
    related: str = Field("", description="Record this is about, e.g. 'ticket:3'.")


@tool(
    "create_task",
    """Hand work to a person: an escalation, a follow-up call, a manual check. Use it whenever
    the case needs judgment or access you don't have.""",
    risk="write",
)
def create_task(args: CreateTask, ctx: ToolContext) -> dict:
    task_id = db.execute(
        "INSERT INTO tasks (title, detail, assignee, related) VALUES (?,?,?,?)",
        (args.title, args.detail, args.assignee, args.related),
    )
    db.audit(ctx.actor, "task.created", {"task_id": task_id, "assignee": args.assignee})
    return {"task_id": task_id, "assignee": args.assignee}
