"""Tool registry.

A tool is a plain function with a Pydantic input model. The registry gives the model a JSON
schema, validates every call, runs business pre-checks, and decides whether the call runs
now or waits in the human approval queue.
"""

from __future__ import annotations

import typing
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel

from opspilot.core import policy as policy_store
from opspilot.core.config import Settings
from opspilot.core.policy import Policy


class ToolError(Exception):
    """A business-rule failure the model should see and can recover from."""


@dataclass
class ToolContext:
    run_id: int | None
    agent: str
    settings: Settings
    actor: str = "agent"
    autonomy: str = "assisted"  # shadow | assisted | autonomous
    policy: Policy = field(default_factory=policy_store.active)

    @property
    def autonomous(self) -> bool:
        return self.autonomy == "autonomous"


ApprovalRule = Callable[[Any, ToolContext], str | None]


@dataclass
class Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    fn: Callable[[Any, ToolContext], Any]
    risk: Literal["read", "write"] = "read"
    # Returns a reason when a person must approve this specific call, else None.
    needs_approval: ApprovalRule | None = None
    # Raises ToolError when the call is invalid, before anything is queued or run.
    precheck: Callable[[Any, ToolContext], None] | None = None
    tags: set[str] = field(default_factory=set)

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": clean_schema(self.input_model.model_json_schema()),
        }


REGISTRY: dict[str, Tool] = {}


def tool(
    name: str,
    description: str,
    *,
    risk: Literal["read", "write"] = "read",
    needs_approval: ApprovalRule | None = None,
    precheck: Callable[[Any, ToolContext], None] | None = None,
) -> Callable[[Callable[[Any, ToolContext], Any]], Tool]:
    """Register a function `fn(args: SomeModel, ctx: ToolContext)` as a tool."""

    def wrap(fn: Callable[[Any, ToolContext], Any]) -> Tool:
        input_model = typing.get_type_hints(fn)["args"]
        registered = Tool(name, description.strip(), input_model, fn, risk, needs_approval, precheck)
        if name in REGISTRY:
            raise ValueError(f"duplicate tool name: {name}")
        REGISTRY[name] = registered
        return registered

    return wrap


def always(reason: str) -> ApprovalRule:
    return lambda _args, _ctx: reason


def get_tool(name: str) -> Tool:
    try:
        return REGISTRY[name]
    except KeyError:
        raise ToolError(f"unknown tool: {name}") from None


def clean_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Drop Pydantic's 'title' noise so the schema the model reads stays short."""
    if isinstance(schema, dict):
        return {
            key: clean_schema(value)
            for key, value in schema.items()
            if not (key == "title" and isinstance(value, str))
        }
    if isinstance(schema, list):
        return [clean_schema(item) for item in schema]
    return schema
