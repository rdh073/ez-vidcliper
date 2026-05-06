"""Agent runtime — Protocol + default stub + Pydantic AI adapter.

The runtime turns a user message + history into an async stream of
:class:`AgentEvent` instances. Routes (`backend/routes/agent.py`) consume
events and forward them as Server-Sent Events.

Selection precedence:

1. ``set_runtime(...)`` — programmatic injection (tests / DI)
2. ``CLIPER_AGENT_RUNTIME`` env var — ``stub`` (default) or ``pydantic_ai``
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal, Protocol, runtime_checkable
from uuid import uuid4


# ── Event taxonomy (mirrors frontend types.ts AgentEvent) ──────────────────────

@dataclass
class TokenEvent:
    type: Literal["token"] = "token"
    text: str = ""


@dataclass
class ToolCallEvent:
    type: Literal["tool_call"] = "tool_call"
    tool_call: dict = field(default_factory=dict)


@dataclass
class ToolResultEvent:
    type: Literal["tool_result"] = "tool_result"
    tool_call_id: str = ""
    result_json: str = ""
    latency_ms: int = 0
    cost_usd: float | None = None


@dataclass
class ToolErrorEvent:
    type: Literal["tool_error"] = "tool_error"
    tool_call_id: str = ""
    error: str = ""


@dataclass
class TokensUsedEvent:
    type: Literal["tokens_used"] = "tokens_used"
    in_: int = 0   # serialized as "in" by routes
    out: int = 0
    cost_usd: float = 0.0


@dataclass
class DoneEvent:
    type: Literal["done"] = "done"


@dataclass
class ErrorEvent:
    type: Literal["error"] = "error"
    error: str = ""


AgentEvent = (
    TokenEvent | ToolCallEvent | ToolResultEvent | ToolErrorEvent
    | TokensUsedEvent | DoneEvent | ErrorEvent
)


# ── Protocol ──────────────────────────────────────────────────────────────────

@runtime_checkable
class AgentRuntime(Protocol):
    """Anything that turns a user turn + history into an event stream."""

    def stream(
        self,
        *,
        user_text: str,
        history: list[dict],
        provider: str,
        model: str,
        tools: list[dict],
        deps: Any | None = None,
    ) -> AsyncIterator[AgentEvent]:
        ...


# ── StubAgentRuntime — no external deps, used by default + tests ─────────────

class StubAgentRuntime:
    """Scripted runtime that emits a believable event sequence.

    Useful for:
      - Local UI development without LLM API keys
      - Backend tests that exercise SSE event plumbing without hitting the network
      - First-run smoke test before the user sets CLIPER_AGENT_RUNTIME=pydantic_ai

    The stub demonstrates the full event taxonomy: a tool call with result,
    streamed tokens, token-usage tally, and done.
    """

    async def stream(
        self,
        *,
        user_text: str,
        history: list[dict],
        provider: str,
        model: str,
        tools: list[dict],
        deps: Any | None = None,
    ) -> AsyncIterator[AgentEvent]:
        # Demonstrate one tool call so the frontend can render the recess card
        if tools:
            first_tool = tools[0]
            call_id = f"tc_{uuid4().hex[:8]}"
            yield ToolCallEvent(tool_call={
                "id": call_id,
                "name": first_tool.get("name", "unknown"),
                "argsJson": "{}",
                "status": "running",
            })
            await asyncio.sleep(0.05)
            yield ToolResultEvent(
                tool_call_id=call_id,
                result_json='{"stub": true, "note": "set CLIPER_AGENT_RUNTIME=pydantic_ai for real tool calls"}',
                latency_ms=42,
                cost_usd=0.00001,
            )

        # Stream a canned response token by token
        words = (
            f"(Stub runtime) You said: {user_text!r}. "
            f"I would normally answer using {provider}:{model}, but the stub runtime is active. "
            "Set CLIPER_AGENT_RUNTIME=pydantic_ai and install pydantic-ai to enable live agents."
        ).split(" ")

        for w in words:
            await asyncio.sleep(0.01)
            yield TokenEvent(text=w + " ")

        yield TokensUsedEvent(in_=len(user_text.split()), out=len(words), cost_usd=0.0)
        yield DoneEvent()


# ── Pydantic AI adapter (lazy import) ─────────────────────────────────────────

class PydanticAIAgentRuntime:
    """Adapter that delegates to a ``pydantic_ai.Agent``.

    This is the production runtime. It is instantiated only when the user
    explicitly opts in (``CLIPER_AGENT_RUNTIME=pydantic_ai``) and pydantic-ai
    is installed.

    The implementation is intentionally a thin shell — it documents the shape
    a real wiring should take. Filling it in is a follow-up task that owns
    Pydantic AI's actual API surface (``Agent.run_stream``, ``@agent.tool``
    decorators, ``deps_type``). Until then, calling this raises with a clear
    explanation.
    """

    def __init__(self) -> None:
        try:
            import pydantic_ai  # noqa: F401
        except ImportError as e:
            raise ImportError(
                "pydantic-ai is required for runtime='pydantic_ai'. "
                "Install with: pip install pydantic-ai"
            ) from e

    async def stream(  # type: ignore[empty-body]
        self,
        *,
        user_text: str,
        history: list[dict],
        provider: str,
        model: str,
        tools: list[dict],
        deps: Any | None = None,
    ) -> AsyncIterator[AgentEvent]:
        # TODO: Pydantic-AI wiring lives here.
        #
        # Sketch (see docs/agent-runtime.md):
        #
        #   from pydantic_ai import Agent
        #   agent = Agent(f"{provider}:{model}", deps_type=type(deps))
        #   for spec in tools:
        #       agent._register_tool(spec)   # via @agent.tool
        #   async with agent.run_stream(user_text, message_history=history, deps=deps) as result:
        #       async for delta in result.stream_text(delta=True):
        #           yield TokenEvent(text=delta)
        #       usage = result.usage()
        #       yield TokensUsedEvent(in_=usage.request_tokens, out=usage.response_tokens, cost_usd=...)
        #       yield DoneEvent()
        raise NotImplementedError(
            "PydanticAIAgentRuntime.stream is a documented shell. "
            "Implement against pydantic_ai.Agent — see docs/agent-runtime.md."
        )
        # Make this a proper async generator type
        if False:  # pragma: no cover
            yield TokenEvent(text="")  # type: ignore[unreachable]


# ── Module-level singleton + injection ─────────────────────────────────────────

_runtime: AgentRuntime | None = None


def get_runtime() -> AgentRuntime:
    """Resolve and cache the runtime per ``CLIPER_AGENT_RUNTIME`` env."""
    global _runtime
    if _runtime is None:
        kind = os.environ.get("CLIPER_AGENT_RUNTIME", "stub").lower()
        if kind == "pydantic_ai":
            _runtime = PydanticAIAgentRuntime()
        else:
            _runtime = StubAgentRuntime()
    return _runtime


def set_runtime(runtime: AgentRuntime) -> None:
    """Override the active runtime (tests, alternate adapters)."""
    global _runtime
    _runtime = runtime


def reset_runtime() -> None:
    """Clear the cached runtime so the next ``get_runtime`` re-resolves env."""
    global _runtime
    _runtime = None
