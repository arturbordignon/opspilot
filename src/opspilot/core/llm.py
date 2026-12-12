"""Model clients behind one small interface, so the agent loop can be tested offline.

`ClaudeLLM` calls the Messages API. `ScriptedLLM` replays canned turns for tests and demos.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any, Protocol

from opspilot.core.config import cost_usd


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class LLMTurn:
    content: list[Any]  # blocks exactly as returned; appended back to the history unchanged
    text: str
    tool_calls: list[ToolCall]
    stop_reason: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    refusal_category: str | None = None

    @property
    def cost_usd(self) -> float:
        return cost_usd(
            self.model, self.input_tokens, self.output_tokens,
            self.cache_read_tokens, self.cache_write_tokens,
        )


class LLM(Protocol):
    model: str

    def complete(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMTurn: ...


class ClaudeLLM:
    """Claude through the Anthropic SDK.

    - Adaptive thinking is always on for Opus 5.5; `effort` is the cost/quality dial.
    - The system prompt and tool list are cached, since every step of every run re-sends them.
    - Server-side fallbacks retry a policy-declined request on another model inside the call.
    """

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "medium", max_tokens: int = 16000):
        import anthropic

        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens

    def complete(self, system, messages, tools) -> LLMTurn:
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=tools,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        usage = response.usage
        details = getattr(response, "stop_details", None)
        return LLMTurn(
            content=list(response.content),
            text="\n".join(b.text for b in response.content if b.type == "text").strip(),
            tool_calls=[
                ToolCall(b.id, b.name, dict(b.input)) for b in response.content if b.type == "tool_use"
            ],
            stop_reason=response.stop_reason or "",
            model=response.model or self.model,
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
            refusal_category=getattr(details, "category", None) if details else None,
        )


@dataclass
class ScriptedLLM:
    """Replays a fixed list of turns. Each turn is {"text": str, "tools": [(name, input), ...]}."""

    turns: list[dict[str, Any]]
    model: str = "scripted-offline"
    calls: list[list[dict[str, Any]]] = field(default_factory=list)
    _ids: itertools.count = field(default_factory=itertools.count)

    def complete(self, system, messages, tools) -> LLMTurn:
        self.calls.append(list(messages))
        if not self.turns:
            raise RuntimeError("ScriptedLLM ran out of turns")
        turn = self.turns.pop(0)
        calls = [ToolCall(f"toolu_{next(self._ids)}", name, args) for name, args in turn.get("tools", [])]
        content: list[dict[str, Any]] = []
        if turn.get("text"):
            content.append({"type": "text", "text": turn["text"]})
        content += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in calls]
        return LLMTurn(
            content=content,
            text=turn.get("text", ""),
            tool_calls=calls,
            stop_reason=turn.get("stop_reason", "tool_use" if calls else "end_turn"),
            model=self.model,
            input_tokens=turn.get("input_tokens", 0),
            output_tokens=turn.get("output_tokens", 0),
        )


def default_llm() -> LLM:
    from opspilot.core.config import get_settings
    from opspilot.demo import live

    if live.enabled():  # the public demo never calls a model
        return live.DemoLLM()
    settings = get_settings()
    return ClaudeLLM(settings.model, settings.effort)
