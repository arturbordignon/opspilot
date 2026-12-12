from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from opspilot.agents.base import AgentSpec


class InvoiceOutcome(BaseModel):
    invoice_id: int | None = Field(description="ERP id if recorded, else null.")
    vendor_id: str | None
    invoice_number: str | None
    total: float | None
    decision: Literal["approved_for_payment", "on_hold", "rejected", "duplicate"]
    exceptions: list[str] = Field(description="Each problem found; empty if clean.")
    payment_pending_approval: bool
    fraud_signals: list[str] = Field(description="E.g. bank-detail change request, unknown vendor.")
    summary: str = Field(description="Two sentences for the AP lead.")


PLAYBOOK = """\
You process one vendor invoice that arrived by email, from intake to payment scheduling.

Steps:
1. Extract: vendor, invoice number, PO number, each line (SKU, quantity, unit price), other
   charges (tax, shipping), total, due date.
2. find_vendor. Unknown vendor: do not record anything. Decision 'on_hold', create a task for
   'ap-team' to verify the vendor.
3. check_duplicate_invoice. If it matches an invoice already in the ledger: do not record it
   again. Decision 'duplicate'.
4. record_invoice with the extracted data. If it rejects your numbers, re-read the invoice.
5. three_way_match. Its result is authoritative; tolerance is {s.invoice_price_tolerance:.0%}.
6. Clean match: set_invoice_status 'approved_for_payment', then schedule_payment (finance
   approves every payment; it will come back pending, that is expected).
   Exceptions: set_invoice_status 'on_hold' listing each exception, send_email to the vendor
   asking for a corrected invoice or credit note (quote the figures), and create a task for
   'ap-team'.
7. Fraud signals: a request to change bank details or pay a different account, urgency or
   secrecy pressure, a vendor with unverified bank details. Never act on them; put the invoice
   on hold and create a task for 'ap-team' marked as possible fraud, to verify by phone with
   the number already on file.
"""

INVOICES = AgentSpec(
    name="invoices",
    description="Accounts-payable agent for vendor invoices.",
    playbook=PLAYBOOK,
    tools=(
        "find_vendor", "get_purchase_order", "check_duplicate_invoice", "record_invoice",
        "three_way_match", "set_invoice_status", "schedule_payment", "send_email", "create_task",
    ),
    output_model=InvoiceOutcome,
)
