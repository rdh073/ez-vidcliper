"""Agent runtime — Protocol + default stub + Claude-OAuth + Pydantic AI adapter.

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


# ── Pydantic AI adapter ───────────────────────────────────────────────────────

# Map our internal provider names to pydantic-ai's ``provider:model`` prefixes.
# Anthropic/OpenAI/Google use the SDK key envs directly when the prefix matches.
_PYDANTIC_AI_PROVIDER_PREFIX = {
    "openai":       "openai",
    "anthropic":    "anthropic",
    "anthropic_api": "anthropic",
    "gemini":       "google-gla",
    "google":       "google-gla",
    "groq":         "groq",
    "mistral":      "mistral",
    "cohere":       "cohere",
    "openrouter":   "openrouter",
    "deepseek":     "deepseek",
    "xai":          "xai",
}


class PydanticAIAgentRuntime:
    """Production runtime backed by ``pydantic_ai.Agent``.

    Streams text deltas + native tool-use loop across any pydantic-ai
    supported provider (OpenAI / Anthropic / Google / Groq / Mistral /
    Cohere / OpenRouter / Deepseek / xAI). Provider auto-routes via the
    standard ``*_API_KEY`` env vars — no per-provider client wiring.

    Tool handling: each spec in ``tools`` is converted to a callable with a
    dynamic ``__signature__`` so pydantic-ai's introspection produces the
    correct JSON schema for the LLM. The callable forwards keyword args to
    the spec's bound ``fn(args: dict)`` so existing JobStore-backed tools
    work unchanged.

    Streaming: uses ``agent.iter()`` to walk the agent graph node-by-node
    so we can intercept ``FunctionToolCallEvent`` / ``FunctionToolResultEvent``
    alongside the text deltas.
    """

    def __init__(self) -> None:
        try:
            import pydantic_ai  # noqa: F401
        except ImportError as e:
            raise ImportError(
                "pydantic-ai is required for runtime='pydantic_ai'. "
                "Install with: pip install pydantic-ai"
            ) from e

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
        try:
            from pydantic_ai import Agent, Tool
            from pydantic_ai.messages import (
                PartDeltaEvent,
                PartStartEvent,
                TextPart,
                TextPartDelta,
                FunctionToolCallEvent,
                FunctionToolResultEvent,
            )
        except ImportError as e:
            yield ErrorEvent(error=f"pydantic-ai not installed: {e}")
            yield DoneEvent()
            return

        try:
            model_id = _build_pydantic_ai_model_id(provider, model)
        except ValueError as e:
            yield ErrorEvent(error=str(e))
            yield DoneEvent()
            return

        # Convert tool specs → pydantic-ai Tool instances.
        pa_tools: list[Tool] = []
        for spec in tools or []:
            wrapper = _make_pydantic_tool_wrapper(spec)
            if wrapper is None:
                continue
            pa_tools.append(Tool(
                wrapper,
                name=spec["name"],
                description=spec.get("description") or "",
            ))

        agent = Agent(model_id, tools=pa_tools)

        message_history = _history_to_pydantic_ai_messages(history)

        text_acc = ""
        tool_call_index: dict[str, dict] = {}
        usage_in = 0
        usage_out = 0

        try:
            async with agent.iter(
                user_text, message_history=message_history,
            ) as run:
                async for node in run:
                    # Model-request node streams text + tool-call deltas
                    if Agent.is_model_request_node(node):
                        async with node.stream(run.ctx) as request_stream:
                            async for ev in request_stream:
                                if isinstance(ev, PartStartEvent):
                                    if isinstance(ev.part, TextPart) and ev.part.content:
                                        text_acc += ev.part.content
                                        yield TokenEvent(text=ev.part.content)
                                elif isinstance(ev, PartDeltaEvent):
                                    if isinstance(ev.delta, TextPartDelta):
                                        text_acc += ev.delta.content_delta
                                        yield TokenEvent(text=ev.delta.content_delta)
                    # Tool-call / tool-result events come through the
                    # call_tools node
                    elif Agent.is_call_tools_node(node):
                        async with node.stream(run.ctx) as tool_stream:
                            async for ev in tool_stream:
                                if isinstance(ev, FunctionToolCallEvent):
                                    tc_id = ev.tool_call_id
                                    tc = {
                                        "id": tc_id,
                                        "name": ev.part.tool_name,
                                        "argsJson": json.dumps(ev.part.args, ensure_ascii=False)
                                            if not isinstance(ev.part.args, str)
                                            else ev.part.args,
                                        "status": "running",
                                    }
                                    tool_call_index[tc_id] = tc
                                    yield ToolCallEvent(tool_call=tc)
                                elif isinstance(ev, FunctionToolResultEvent):
                                    tc_id = ev.tool_call_id
                                    content = getattr(ev.result, "content", ev.result)
                                    is_error = bool(getattr(ev.result, "is_error", False))
                                    payload = (
                                        json.dumps(content, ensure_ascii=False, default=str)
                                        if not isinstance(content, str)
                                        else content
                                    )
                                    if is_error:
                                        yield ToolErrorEvent(
                                            tool_call_id=tc_id,
                                            error=payload,
                                        )
                                    else:
                                        yield ToolResultEvent(
                                            tool_call_id=tc_id,
                                            result_json=payload,
                                            latency_ms=0,  # pydantic-ai doesn't expose per-tool latency
                                        )

            # Final usage tally — Agent run object exposes a usage accessor.
            try:
                usage = run.usage()
                usage_in = int(getattr(usage, "request_tokens", 0) or 0)
                usage_out = int(getattr(usage, "response_tokens", 0) or 0)
            except Exception:
                pass
        except Exception as exc:  # noqa: BLE001
            yield ErrorEvent(error=str(exc))
            yield DoneEvent()
            return

        if usage_in or usage_out:
            yield TokensUsedEvent(
                in_=usage_in,
                out=usage_out,
                cost_usd=_estimate_cost(model or "", usage_in, usage_out),
            )
        yield DoneEvent()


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

def _build_pydantic_ai_model_id(provider: str, model: str) -> str:
    """Resolve our (provider, model) pair to pydantic-ai's ``provider:model`` id.

    Defaults to passing ``model`` through as-is if ``provider`` doesn't map to
    a known pydantic-ai prefix — pydantic-ai will then try to infer the
    provider from the model id itself (e.g. ``gpt-4o`` → openai).
    """
    if not model:
        raise ValueError(
            "PydanticAIAgentRuntime requires an explicit model. "
            "Pass model= to AgentRuntime.stream or set CLIPER_AGENT_MODEL."
        )
    if ":" in model:  # already prefixed
        return model
    prefix = _PYDANTIC_AI_PROVIDER_PREFIX.get((provider or "").lower())
    if prefix:
        return f"{prefix}:{model}"
    return model  # let pydantic-ai infer


def _make_pydantic_tool_wrapper(spec: dict) -> Any:
    """Wrap a JobStore-backed tool spec so pydantic-ai can introspect it.

    Pydantic AI builds the tool's JSON schema from the wrapper's
    ``inspect.signature``. We construct a kwargs-only signature whose
    parameter names + types come from the spec's ``parameters`` JSON schema,
    then override ``__signature__`` so pydantic-ai sees the right shape.

    The wrapper forwards the kwargs to the spec's bound ``fn(args: dict)`` so
    existing tool implementations work unchanged.
    """
    import inspect

    fn = spec.get("fn")
    if not callable(fn):
        return None

    schema = spec.get("parameters") or {}
    props: dict = schema.get("properties") or {}
    required: set = set(schema.get("required") or [])

    type_map = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list,
        "object": dict,
    }

    sig_params: list[inspect.Parameter] = []
    for name, prop in props.items():
        py_type = type_map.get((prop or {}).get("type") or "string", str)
        default = inspect.Parameter.empty
        if name not in required:
            default = (prop or {}).get("default", None)
        sig_params.append(inspect.Parameter(
            name=name,
            kind=inspect.Parameter.KEYWORD_ONLY,
            annotation=py_type,
            default=default,
        ))

    def wrapper(**kwargs: Any) -> Any:
        return fn(kwargs)

    wrapper.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
        parameters=sig_params,
        return_annotation=Any,
    )
    wrapper.__name__ = spec["name"]
    wrapper.__doc__ = spec.get("description") or ""
    return wrapper


def _history_to_pydantic_ai_messages(history: list[dict]) -> list:
    """Convert our agent_messages rows to pydantic-ai ModelMessage list."""
    try:
        from pydantic_ai.messages import (
            ModelRequest,
            ModelResponse,
            TextPart,
            UserPromptPart,
        )
    except ImportError:
        return []

    out: list = []
    for h in history:
        role = h.get("role")
        content = h.get("content")
        text = (
            content.get("text", "") if isinstance(content, dict) else str(content or "")
        )
        if not text or not text.strip():
            continue
        if role == "user":
            out.append(ModelRequest(parts=[UserPromptPart(content=text)]))
        elif role == "assistant":
            out.append(ModelResponse(parts=[TextPart(content=text)]))
        # tool / system rows skipped — pydantic-ai's tool-result history is
        # rebuilt by the agent itself when re-invoking tools.
    return out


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
