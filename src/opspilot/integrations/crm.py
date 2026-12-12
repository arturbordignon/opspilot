"""Sales tools: CRM lookup, firmographic enrichment, lead records."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from opspilot.core import db
from opspilot.core.tools import ToolContext, ToolError, tool

FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "example.com"}


class FindLead(BaseModel):
    email: str = Field(description="The sender's email; the company domain is matched too.")


@tool("find_lead", "Find existing CRM leads with this email or from the same company domain.")
def find_lead(args: FindLead, ctx: ToolContext) -> dict:
    domain = args.email.split("@")[-1].lower()
    if domain in FREE_MAIL:
        rows = db.query("SELECT * FROM leads WHERE lower(email) = lower(?)", (args.email,))
    else:
        rows = db.query(
            "SELECT * FROM leads WHERE lower(email) = lower(?) OR company_domain = ?",
            (args.email, domain),
        )
    return {"existing_leads": rows, "count": len(rows)}


class EnrichCompany(BaseModel):
    domain: str = Field(description="Company web domain, e.g. 'greenleafhotels.example'.")


@tool(
    "enrich_company",
    """Firmographics for a company domain (industry, size, revenue, notes). A free-mail domain
    means the sender is probably an individual, not a business.""",
)
def enrich_company(args: EnrichCompany, ctx: ToolContext) -> dict:
    domain = args.domain.lower().removeprefix("www.")
    if domain in FREE_MAIL:
        return {"found": False, "free_mail": True}
    company = db.query_one("SELECT * FROM companies WHERE domain = ?", (domain,))
    return {"found": bool(company), "company": company, "free_mail": False}


class UpsertLead(BaseModel):
    name: str
    email: str
    company_domain: str
    title: str = ""
    message: str = Field(description="One-paragraph summary of what they want: product, volume, timing.")
    score: int = Field(ge=0, le=100)
    tier: Literal["A", "B", "C", "disqualified"]
    status: Literal["new", "qualified", "nurture", "disqualified"]
    owner: str | None = Field(None, description="'jordan.lee' for tier A, 'sam.rivera' for tier B, none otherwise.")
    existing_lead_id: int | None = Field(None, description="Set to update a lead found by find_lead.")


@tool("upsert_lead", "Create a CRM lead, or update an existing one when existing_lead_id is set.", risk="write")
def upsert_lead(args: UpsertLead, ctx: ToolContext) -> dict:
    fields = args.model_dump(exclude={"existing_lead_id"})
    if args.existing_lead_id:
        if not db.query_one("SELECT id FROM leads WHERE id = ?", (args.existing_lead_id,)):
            raise ToolError(f"Lead {args.existing_lead_id} not found.")
        sets = ", ".join(f"{k} = :{k}" for k in fields)
        db.execute(f"UPDATE leads SET {sets} WHERE id = :id", {**fields, "id": args.existing_lead_id})
        lead_id = args.existing_lead_id
    else:
        cols = ", ".join(fields)
        lead_id = db.execute(
            f"INSERT INTO leads ({cols}) VALUES ({', '.join(':' + k for k in fields)})", fields
        )
    db.audit(ctx.actor, "lead.upserted", {"lead_id": lead_id, "tier": args.tier, "owner": args.owner})
    return {"lead_id": lead_id, "tier": args.tier, "owner": args.owner}
