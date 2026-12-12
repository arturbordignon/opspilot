"""Support tools: customer and order lookup, knowledge base, refunds, ticket updates."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from opspilot.core import db
from opspilot.core.tools import ToolContext, ToolError, tool
from opspilot.integrations import knowledge

Category = Literal[
    "order_status", "return_refund", "damaged_item", "cancel_change", "warranty", "account",
    "wholesale", "other",
]
Priority = Literal["low", "normal", "high", "urgent"]


class LookupCustomer(BaseModel):
    email: str


@tool("lookup_customer", "Find a customer by email, with their orders, newest first.")
def lookup_customer(args: LookupCustomer, ctx: ToolContext) -> dict:
    customer = db.query_one("SELECT * FROM customers WHERE lower(email) = lower(?)", (args.email,))
    if not customer:
        return {"found": False, "note": "No customer with that email. Ask for the order number."}
    orders = db.query(
        "SELECT * FROM orders WHERE customer_id = ? ORDER BY ordered_at DESC", (customer["id"],)
    )
    return {"found": True, "customer": customer, "orders": orders}


class GetOrder(BaseModel):
    order_id: str = Field(description="Order id such as 'O-1003'.")


@tool("get_order", "Get one order with any refunds already issued for it.")
def get_order(args: GetOrder, ctx: ToolContext) -> dict:
    order = db.query_one("SELECT * FROM orders WHERE id = ?", (args.order_id.upper(),))
    if not order:
        raise ToolError(f"Order {args.order_id} not found.")
    refunds = db.query("SELECT * FROM refunds WHERE order_id = ?", (order["id"],))
    return {"order": order, "refunds": refunds}


class SearchKb(BaseModel):
    query: str = Field(description="What policy or answer you need, in plain words.")


@tool(
    "search_kb",
    """Search the help-centre and policy articles. Base every policy statement in a reply on
    an article returned here, and cite its id.""",
)
def search_kb(args: SearchKb, ctx: ToolContext) -> dict:
    hits = knowledge.search(args.query)
    return {"results": hits or [], "note": "" if hits else "No article matched; escalate if unsure."}


class IssueRefund(BaseModel):
    order_id: str
    amount: float = Field(gt=0, description="Amount in USD, at most the order amount.")
    reason: str = Field(description="Why, with the policy article id, e.g. 'Arrived damaged (KB-02)'.")


def _refund_precheck(args: IssueRefund, ctx: ToolContext) -> None:
    order = db.query_one("SELECT * FROM orders WHERE id = ?", (args.order_id.upper(),))
    if not order:
        raise ToolError(f"Order {args.order_id} not found.")
    already = db.query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM refunds "
        "WHERE order_id = ? AND status != 'rejected'",
        (order["id"],),
    )["total"]
    if args.amount + already > order["amount"] + 0.005:
        raise ToolError(
            f"Refund of {args.amount:.2f} plus {already:.2f} already refunded exceeds the order "
            f"amount {order['amount']:.2f}."
        )


def _refund_approval(args: IssueRefund, ctx: ToolContext) -> str | None:
    limits = ctx.policy.limits
    limit = limits.refund_autonomous if ctx.autonomous else limits.refund_assisted
    if args.amount > limit:
        return f"Refund of ${args.amount:.2f} is above the ${limit:.0f} {ctx.autonomy} limit."
    return None


@tool(
    "issue_refund",
    """Refund an order to the original payment method. Refunds above the auto-approval limit
    go to a person first; the result tells you which happened.""",
    risk="write",
    precheck=_refund_precheck,
    needs_approval=_refund_approval,
)
def issue_refund(args: IssueRefund, ctx: ToolContext) -> dict:
    _refund_precheck(args, ctx)
    refund_id = db.execute(
        "INSERT INTO refunds (order_id, amount, reason, status) VALUES (?,?,?,?)",
        (args.order_id.upper(), args.amount, args.reason, "issued"),
    )
    db.audit(ctx.actor, "refund.issued", {"refund_id": refund_id, **args.model_dump()})
    return {"refund_id": refund_id, "status": "issued", "amount": args.amount}


class CancelOrder(BaseModel):
    order_id: str


@tool("cancel_order", "Cancel an order. Only works while the order status is 'processing'.", risk="write")
def cancel_order(args: CancelOrder, ctx: ToolContext) -> dict:
    order = db.query_one("SELECT * FROM orders WHERE id = ?", (args.order_id.upper(),))
    if not order:
        raise ToolError(f"Order {args.order_id} not found.")
    if order["status"] != "processing":
        raise ToolError(f"Order is '{order['status']}', not 'processing'; it can't be cancelled.")
    db.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (order["id"],))
    db.audit(ctx.actor, "order.cancelled", {"order_id": order["id"]})
    return {"order_id": order["id"], "status": "cancelled"}


class UpdateTicket(BaseModel):
    ticket_id: int
    category: Category
    priority: Priority
    status: Literal["open", "pending_customer", "pending_internal", "solved"]


@tool("update_ticket", "Set a ticket's category, priority and status.", risk="write")
def update_ticket(args: UpdateTicket, ctx: ToolContext) -> dict:
    if not db.query_one("SELECT id FROM tickets WHERE id = ?", (args.ticket_id,)):
        raise ToolError(f"Ticket {args.ticket_id} not found.")
    db.execute(
        "UPDATE tickets SET category = ?, priority = ?, status = ? WHERE id = ?",
        (args.category, args.priority, args.status, args.ticket_id),
    )
    return {"ticket_id": args.ticket_id, "updated": True}


class ReplyToCustomer(BaseModel):
    ticket_id: int
    body: str = Field(description="The reply, in the customer's language, warm and specific.")


@tool(
    "reply_to_customer",
    """Send a reply on the customer's ticket. Never promise a refund or replacement that has
    not been issued or approved yet; say it is being reviewed instead.""",
    risk="write",
)
def reply_to_customer(args: ReplyToCustomer, ctx: ToolContext) -> dict:
    if not db.query_one("SELECT id FROM tickets WHERE id = ?", (args.ticket_id,)):
        raise ToolError(f"Ticket {args.ticket_id} not found.")
    reply_id = db.execute(
        "INSERT INTO ticket_replies (ticket_id, body, author) VALUES (?,?,?)",
        (args.ticket_id, args.body, f"agent:{ctx.agent}"),
    )
    return {"reply_id": reply_id, "sent": True}
