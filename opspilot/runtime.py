"""The agent loop.

A hand-written loop over the Messages API rather than a framework, because the parts a
client cares about live inside it: approval gates, per-step tracing, step budgets, input
validation and a typed final outcome.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from . import approvals
from .agents.base import AgentSpec
from .config import Settings, get_settings
from .llm import LLM, ToolCall
from .tools import ToolContext, ToolError, get_tool
from .tracing import RunTrace

SUBMIT = "submit_outcome"
NUDGE = (
    f"You ended your turn without calling {SUBMIT}. Finish any remaining actions, then call "
    f"{SUBMIT} with the final outcome."
)


@dataclass
class RunResult:
    run_id: int
    status: str  # completed | failed | refused
    outcome: dict[str, Any] | None
    error: str | None = None


def _submit_tool(output_model: type[BaseModel]) -> dict[str, Any]:
    from .tools import _clean_schema

    return {
        "name": SUBMIT,
        "description": "Record the final outcome of this case. Call it exactly once, as your last action.",
        "input_schema": _clean_schema(output_model.model_json_schema()),
    }


def _tool_result(call: ToolCall, payload: Any, is_error: bool = False) -> dict[str, Any]:
    block = {
        "type": "tool_result",
        "tool_use_id": call.id,
        "content": json.dumps(payload, default=str, ensure_ascii=False),
    }
    if is_error:
        block["is_error"] = True
    return block


def dispatch(call: ToolCall, spec: AgentSpec, ctx: ToolContext) -> tuple[Any, bool, str]:
    """Run one tool call. Returns (payload, is_error, kind) where kind is tool|approval."""
    if call.name not in spec.tools:
        return {"error": f"Tool '{call.name}' is not available to the {spec.name} agent."}, True, "tool"
    tool = get_tool(call.name)
    try:
        args = tool.input_model.model_validate(call.input)
    except ValidationError as exc:
        return {"error": "Invalid arguments", "details": exc.errors(include_url=False)}, True, "tool"
    try:
        if tool.precheck:
            tool.precheck(args, ctx)
        reason = tool.needs_approval(args, ctx) if tool.needs_approval else None
        if reason:
            approval_id = approvals.request(ctx.run_id, spec.name, tool.name, args.model_dump(), reason)
            return {
                "status": "pending_approval",
                "approval_id": approval_id,
                "reason": reason,
                "note": "NOT executed yet. A person will review it. Tell the requester it is under review.",
            }, False, "approval"
        return tool.fn(args, ctx), False, "tool"
    except ToolError as exc:
        return {"error": str(exc)}, True, "tool"


def run_agent(
    spec: AgentSpec,
    user_content: str,
    llm: LLM,
    *,
    parent_id: int | None = None,
    channel: str = "",
    settings: Settings | None = None,
) -> RunResult:
    settings = settings or get_settings()
    trace = RunTrace(spec.name, user_content, parent_id, channel)
    ctx = ToolContext(trace.run_id, spec.name, settings, actor=f"agent:{spec.name}")
    tools = [get_tool(name).schema() for name in spec.tools] + [_submit_tool(spec.output_model)]
    messages: list[dict[str, Any]] = [{"role": "user", "content": user_content}]
    nudged = False

    try:
        for _ in range(settings.max_steps):
            started = time.monotonic()
            turn = llm.complete(spec.system_prompt(settings), messages, tools)
            trace.step(
                "llm", turn.model,
                output={"text": turn.text, "tool_calls": [c.__dict__ for c in turn.tool_calls],
                        "stop_reason": turn.stop_reason},
                input_tokens=turn.input_tokens + turn.cache_read_tokens + turn.cache_write_tokens,
                output_tokens=turn.output_tokens,
                duration_ms=int((time.monotonic() - started) * 1000),
                cost=turn.cost_usd,
            )
            messages.append({"role": "assistant", "content": turn.content})

            if turn.stop_reason == "refusal":
                error = f"Model declined the request (category: {turn.refusal_category or 'unknown'})."
                trace.finish("refused", error=error)
                return RunResult(trace.run_id, "refused", None, error)
            if turn.stop_reason == "max_tokens":
                raise RuntimeError("Model hit max_tokens mid-turn.")

            if not turn.tool_calls:
                if nudged:
                    raise RuntimeError(f"Agent stopped twice without calling {SUBMIT}.")
                nudged = True
                messages.append({"role": "user", "content": NUDGE})
                continue

            results, outcome = [], None
            for call in turn.tool_calls:
                started = time.monotonic()
                if call.name == SUBMIT:
                    try:
                        outcome = spec.output_model.model_validate(call.input).model_dump()
                        payload, is_error, kind = {"recorded": True}, False, "outcome"
                    except ValidationError as exc:
                        payload = {"error": "Invalid outcome", "details": exc.errors(include_url=False)}
                        is_error, kind = True, "outcome"
                else:
                    payload, is_error, kind = dispatch(call, spec, ctx)
                trace.step(kind, call.name, call.input, payload, is_error=is_error,
                           duration_ms=int((time.monotonic() - started) * 1000))
                results.append(_tool_result(call, payload, is_error))
            # All results go back in one message, which keeps parallel tool calls working.
            messages.append({"role": "user", "content": results})

            if outcome is not None:
                trace.finish("completed", outcome)
                return RunResult(trace.run_id, "completed", outcome)

        raise RuntimeError(f"Step budget of {settings.max_steps} exhausted without an outcome.")
    except Exception as exc:  # noqa: BLE001 - every failure must land in the trace
        trace.step("error", type(exc).__name__, output=str(exc), is_error=True)
        trace.finish("failed", error=str(exc))
        return RunResult(trace.run_id, "failed", None, str(exc))
