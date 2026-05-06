"""Agent runtime — Protocol + default stub + Claude-OAuth + Pydantic AI shell.

The runtime turns a user message + history into an async stream of
:class:`AgentEvent` instances. Routes (`backend/routes/agent.py`) consume
events and forward them as Server-Sent Events.

Selection precedence:

1. ``set_runtime(...)`` — programmatic injection (tests / DI)
2. ``CLIPER_AGENT_RUNTIME`` env var — ``stub`` (default) | ``claude_oauth`` | ``pydantic_ai``
3. ``auto`` — picks ``claude_oauth`` if Claude Code credentials exist, else ``stub``
"""
from __future__ import annotations

import asyncio
import json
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


# ── ClaudeOAuthAgentRuntime — Anthropic Messages API via Claude Code login ───

class ClaudeOAuthAgentRuntime:
    """Production runtime using the user's Claude Code login as auth.

    Reads ``~/.claude/.credentials.json``, refreshes the token if expired,
    and calls Anthropic's Messages API directly with SSE streaming and
    native tool-use blocks.

    Tool execution loop (Anthropic's standard pattern):
      1. Send messages + tools[] with stream=true
      2. Stream content blocks. text blocks → TokenEvent. tool_use blocks
         accumulate into a ToolCallEvent emitted at content_block_stop.
      3. When the model stops with stop_reason="tool_use", run each tool
         locally (via the spec's bound .fn) and append a tool_result message.
      4. Loop back to 1 with the new history. Cap at MAX_TOOL_LOOPS turns.

    Headers + system prefix follow Claude Code's convention exactly so the
    OAuth gate accepts the request — see pipeline/_claude_oauth_auth.py.
    """

    MAX_TOOL_LOOPS = 8

    def __init__(self, model: str = "claude-sonnet-4-6") -> None:
        # Default model is Sonnet 4.6 — better tool-use reliability than Haiku
        # while still cheap enough for an interactive sidebar.
        self.default_model = model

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
        from pipeline._claude_oauth_auth import (
            CLAUDE_API_BASE_URL,
            auth_headers,
            is_available,
            system_with_prefix,
        )

        if not is_available():
            yield ErrorEvent(error=(
                "Claude Code credentials not found. Run `claude` (the CLI) "
                "to log in or pick a different runtime."
            ))
            yield DoneEvent()
            return

        # Build the per-loop tool list. Each spec carries a bound .fn that we
        # call locally when the model emits tool_use.
        local_tools = list(tools or [])
        anthropic_tools = [
            {
                "name": t["name"],
                "description": t.get("description", ""),
                "input_schema": t.get("parameters", {"type": "object", "properties": {}}),
            }
            for t in local_tools
        ]
        tool_fns = {t["name"]: t.get("fn") for t in local_tools if callable(t.get("fn"))}

        chosen_model = model or self.default_model

        # Conversation history → Anthropic message format
        messages = _history_to_anthropic_messages(history)
        messages.append({"role": "user", "content": user_text})

        system_text = system_with_prefix(
            "You are an AI assistant inside the VidCliper dashboard. "
            "Be concise and prefer short answers. When the user asks about "
            "their clips or jobs, use the provided tools instead of guessing."
        )

        for _ in range(self.MAX_TOOL_LOOPS):
            try:
                turn_iter = _stream_one_turn(
                    base_url=CLAUDE_API_BASE_URL,
                    headers=auth_headers(entrypoint="agent_panel"),
                    body={
                        "model": chosen_model,
                        "max_tokens": 4096,
                        "system": system_text,
                        "messages": messages,
                        "tools": anthropic_tools,
                        "stream": True,
                    },
                )
            except Exception as exc:  # noqa: BLE001
                yield ErrorEvent(error=str(exc))
                yield DoneEvent()
                return

            tool_uses: list[dict] = []
            assistant_blocks: list[dict] = []
            stop_reason: str | None = None
            usage_in = 0
            usage_out = 0

            try:
                async for ev in turn_iter:
                    kind = ev.get("type")
                    if kind == "token":
                        yield TokenEvent(text=ev["text"])
                        # Accumulate text into the assistant turn for history
                        if assistant_blocks and assistant_blocks[-1].get("type") == "text":
                            assistant_blocks[-1]["text"] += ev["text"]
                        else:
                            assistant_blocks.append({"type": "text", "text": ev["text"]})
                    elif kind == "tool_call":
                        tc = ev["tool_call"]
                        tool_uses.append(tc)
                        assistant_blocks.append({
                            "type": "tool_use",
                            "id": tc["id"],
                            "name": tc["name"],
                            "input": json.loads(tc.get("argsJson") or "{}"),
                        })
                        yield ToolCallEvent(tool_call=tc)
                    elif kind == "stop_reason":
                        stop_reason = ev["stop_reason"]
                    elif kind == "usage":
                        usage_in = ev.get("input_tokens", 0)
                        usage_out = ev.get("output_tokens", 0)
            except Exception as exc:  # noqa: BLE001
                yield ErrorEvent(error=str(exc))
                yield DoneEvent()
                return

            if usage_in or usage_out:
                yield TokensUsedEvent(
                    in_=usage_in, out=usage_out,
                    cost_usd=_estimate_cost(chosen_model, usage_in, usage_out),
                )

            # Append the assistant turn we just streamed
            if assistant_blocks:
                messages.append({"role": "assistant", "content": assistant_blocks})

            # Stop conditions: end_turn, max_tokens, or no tool_use → done
            if stop_reason != "tool_use" or not tool_uses:
                yield DoneEvent()
                return

            # Execute each tool, emit results, loop
            tool_results: list[dict] = []
            for tc in tool_uses:
                fn = tool_fns.get(tc["name"])
                if fn is None:
                    yield ToolErrorEvent(tool_call_id=tc["id"], error=f"unknown tool: {tc['name']}")
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tc["id"],
                        "is_error": True,
                        "content": f"unknown tool: {tc['name']}",
                    })
                    continue

                args = json.loads(tc.get("argsJson") or "{}")
                t0 = asyncio.get_event_loop().time()
                try:
                    result = await asyncio.to_thread(fn, args)
                    latency_ms = int((asyncio.get_event_loop().time() - t0) * 1000)
                    result_json = json.dumps(result, ensure_ascii=False)
                    yield ToolResultEvent(
                        tool_call_id=tc["id"],
                        result_json=result_json,
                        latency_ms=latency_ms,
                    )
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tc["id"],
                        "content": result_json,
                    })
                except Exception as exc:  # noqa: BLE001
                    yield ToolErrorEvent(tool_call_id=tc["id"], error=str(exc))
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tc["id"],
                        "is_error": True,
                        "content": str(exc),
                    })

            messages.append({"role": "user", "content": tool_results})

        # Loop cap exhausted
        yield ErrorEvent(error=f"tool loop hit MAX_TOOL_LOOPS={self.MAX_TOOL_LOOPS}")
        yield DoneEvent()


# ── Helpers for the OAuth runtime ──────────────────────────────────────────────

def _history_to_anthropic_messages(history: list[dict]) -> list[dict]:
    """Map our stored agent_messages rows to Anthropic message dicts."""
    out: list[dict] = []
    for h in history:
        role = h.get("role")
        content = h.get("content")
        if role == "user":
            text = content.get("text", "") if isinstance(content, dict) else str(content or "")
            if text:
                out.append({"role": "user", "content": text})
        elif role == "assistant":
            text = content.get("text", "") if isinstance(content, dict) else str(content or "")
            if text:
                out.append({"role": "assistant", "content": text})
        # tool / system rows skipped — not part of the bare conversation
    return out


def _estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    """Rough USD estimate. OAuth users on Claude Max don't pay per-token, but
    the dashboard surfaces the equivalent retail cost so users see what their
    subscription is doing."""
    # Per-1M-token retail prices (Apr 2026, from Anthropic public pricing)
    rates = {
        "claude-haiku-4-5":  (1.0, 5.0),
        "claude-sonnet-4-6": (3.0, 15.0),
        "claude-opus-4-7":   (15.0, 75.0),
    }
    inp, outp = rates.get(model, (3.0, 15.0))
    return round((tokens_in * inp + tokens_out * outp) / 1_000_000, 6)


async def _stream_one_turn(
    *, base_url: str, headers: dict[str, str], body: dict,
) -> AsyncIterator[dict]:
    """Drive a single Messages API turn over SSE, yielding normalized events.

    Output event shapes::

        {"type": "token", "text": "..."}
        {"type": "tool_call", "tool_call": {id, name, argsJson, status:"running"}}
        {"type": "stop_reason", "stop_reason": "end_turn"|"tool_use"|...}
        {"type": "usage", "input_tokens": N, "output_tokens": N}

    Uses ``urllib`` in a thread so we don't take an aiohttp dep.
    """
    import urllib.request
    from urllib.error import HTTPError

    payload = json.dumps(body).encode("utf-8")

    def _open():
        req = urllib.request.Request(
            f"{base_url}/v1/messages",
            data=payload,
            headers=headers,
            method="POST",
        )
        return urllib.request.urlopen(req, timeout=120)

    try:
        resp = await asyncio.to_thread(_open)
    except HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        raise RuntimeError(f"Messages API HTTP {e.code}: {detail}") from e

    # Track in-flight tool_use blocks while their input json streams in
    pending_tools: dict[int, dict] = {}

    try:
        # Read SSE one event at a time. urllib's response is sync, so use to_thread per readline.
        while True:
            line: bytes = await asyncio.to_thread(resp.readline)
            if not line:
                break
            text = line.decode("utf-8", errors="ignore").rstrip()
            if not text or text.startswith(":"):
                continue
            if not text.startswith("data:"):
                continue
            data_str = text[5:].strip()
            if not data_str:
                continue
            try:
                data = json.loads(data_str)
            except json.JSONDecodeError:
                continue

            etype = data.get("type")
            if etype == "content_block_start":
                idx = data.get("index", 0)
                block = data.get("content_block") or {}
                if block.get("type") == "tool_use":
                    pending_tools[idx] = {
                        "id": block.get("id", f"tu_{idx}"),
                        "name": block.get("name", "unknown"),
                        "argsJson": "",
                        "status": "running",
                    }
            elif etype == "content_block_delta":
                idx = data.get("index", 0)
                delta = data.get("delta") or {}
                dtype = delta.get("type")
                if dtype == "text_delta":
                    yield {"type": "token", "text": delta.get("text", "")}
                elif dtype == "input_json_delta":
                    if idx in pending_tools:
                        pending_tools[idx]["argsJson"] += delta.get("partial_json", "")
            elif etype == "content_block_stop":
                idx = data.get("index", 0)
                if idx in pending_tools:
                    yield {"type": "tool_call", "tool_call": pending_tools.pop(idx)}
            elif etype == "message_delta":
                delta = data.get("delta") or {}
                if "stop_reason" in delta:
                    yield {"type": "stop_reason", "stop_reason": delta["stop_reason"]}
                usage = data.get("usage") or {}
                if usage:
                    yield {
                        "type": "usage",
                        "input_tokens": int(usage.get("input_tokens") or 0),
                        "output_tokens": int(usage.get("output_tokens") or 0),
                    }
            elif etype == "message_stop":
                break
            elif etype == "error":
                err = (data.get("error") or {}).get("message") or "stream error"
                raise RuntimeError(err)
    finally:
        try:
            resp.close()
        except Exception:
            pass


# ── Module-level singleton + injection ─────────────────────────────────────────

_runtime: AgentRuntime | None = None


def get_runtime() -> AgentRuntime:
    """Resolve and cache the runtime per ``CLIPER_AGENT_RUNTIME`` env.

    Values: ``stub`` (default), ``claude_oauth``, ``pydantic_ai``, ``auto``.
    ``auto`` prefers ``claude_oauth`` when ~/.claude/.credentials.json exists,
    otherwise falls back to ``stub``.
    """
    global _runtime
    if _runtime is None:
        kind = os.environ.get("CLIPER_AGENT_RUNTIME", "stub").lower()
        if kind == "auto":
            from pipeline._claude_oauth_auth import is_available
            kind = "claude_oauth" if is_available() else "stub"
        if kind == "pydantic_ai":
            _runtime = PydanticAIAgentRuntime()
        elif kind == "claude_oauth":
            _runtime = ClaudeOAuthAgentRuntime()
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
