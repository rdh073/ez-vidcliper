"""Agent runtime — Protocol + Stub + Live runtime (pydantic-ai + Claude OAuth).

The route layer consumes an :class:`AgentRuntime` as an async stream of small
events. The production runtime is :class:`LiveAgentRuntime`, which dispatches
by provider:

  * ``claude_oauth`` — direct Anthropic Messages API streaming over httpx,
    using the user's Claude Code login credentials. No SDK dependency on top
    of pydantic-ai because the OAuth path needs custom system-prefix +
    refresh-on-expiry headers that don't map cleanly through provider classes.
  * everything else — pydantic-ai's :class:`pydantic_ai.Agent` with provider
    routing (``openai:gpt-4o-mini`` etc.), tool execution loop, and native
    streaming. We hook into ``agent.iter()`` and forward
    :class:`FunctionToolCallEvent` / :class:`FunctionToolResultEvent`.

Tool visibility is owned by the runtime (not the route): the route always
hands over the full registry, and :class:`AgentRunDeps` carries the
per-turn flags (``allow_tools``, ``job_id``, …). :func:`_filter_visible`
applies the gate uniformly across both runtime paths so ``allow_tools=False``
and per-tool ``visible_when`` predicates produce the same observable shape
on every provider.

Selection precedence:

  1. :func:`set_runtime` — programmatic injection for tests / DI.
  2. ``CLIPER_AGENT_RUNTIME`` env — ``auto`` (default) / ``live`` / ``stub``.
  3. ``auto`` — ``live`` when at least one provider is configured (API key
     in env or Claude Code creds present); otherwise ``stub``.

LangGraph was removed in 2026-05; pydantic-ai owns the model/tool loop now.
"""
from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal, Protocol, runtime_checkable
from uuid import uuid4


# ── Event taxonomy (mirrors frontend types AgentEvent) ────────────────────────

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


# ── Per-turn deps + tool visibility filter ───────────────────────────────────

@dataclass(frozen=True)
class AgentRunDeps:
    """Per-turn context handed from the route to the runtime.

    Drives tool-visibility decisions (which tools the agent should see this
    turn) without re-baking that logic into the route. Both runtime paths
    (pydantic-ai + claude_oauth) read from the same struct so behavior stays
    uniform across providers.
    """

    # Client-controlled gate: each user message carries an `allow_tools`
    # boolean. Casual chat ships False so no model can call tools at all,
    # regardless of system-prompt restraint or per-tool predicates.
    allow_tools: bool = True

    # Active job binding. Some tools (set_job_template, rerender_clip) only
    # make sense when a job is in scope; their visible_when predicates check
    # this. None when the user is on the form view or just chatting.
    job_id: str | None = None

    # Provider-side built-in tools the session has opted into (web_search,
    # web_fetch). Validated against the provider's support set at session
    # create time, so by the time we get here every entry is supported by
    # the chosen provider. Empty tuple = no built-in tools enabled.
    builtin_tools: tuple[str, ...] = ()


def _filter_visible(specs: list[dict], deps: AgentRunDeps) -> list[dict]:
    """Apply the deps-driven visibility gate to a tool registry.

    Two-stage filter:
      1. ``allow_tools=False`` → empty list (the model literally can't call
         anything; equivalent to handing pydantic-ai an empty toolset).
      2. Per-tool ``visible_when(deps) -> bool`` callable on the spec, if
         present. Defaults to always-visible when the field is absent so
         existing tools don't need updating.

    Used by both runtime paths before they construct provider-shaped tool
    lists. Callers that build their own paths should call this first.
    """
    if not deps.allow_tools:
        return []
    return [spec for spec in (specs or []) if _is_visible(spec, deps)]


def _is_visible(spec: dict, deps: AgentRunDeps) -> bool:
    visible_when = spec.get("visible_when")
    if visible_when is None:
        return True
    try:
        return bool(visible_when(deps))
    except Exception:  # noqa: BLE001 — never break the loop on a bad predicate
        return True


def _coerce_run_deps(deps: Any) -> AgentRunDeps:
    """Normalize whatever the route passed into a typed AgentRunDeps.

    Accepts:
      - AgentRunDeps directly (passthrough).
      - Mapping with optional ``allow_tools`` / ``job_id`` keys (route style).
      - Anything else → defaults (allow_tools=True, job_id=None) so legacy
        callers still get sensible behavior.
    """
    if isinstance(deps, AgentRunDeps):
        return deps
    if isinstance(deps, dict):
        builtin = deps.get("builtin_tools") or ()
        return AgentRunDeps(
            allow_tools=bool(deps.get("allow_tools", True)),
            job_id=(str(deps["job_id"]) if deps.get("job_id") else None),
            builtin_tools=tuple(str(t) for t in builtin),
        )
    return AgentRunDeps()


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
    """Scripted runtime emitting a believable event sequence.

    Used for local UI development without LLM API keys, for backend tests
    that exercise SSE plumbing without network, and as the smoke-test runtime
    on a fresh machine.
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
                result_json='{"stub": true, "note": "set CLIPER_AGENT_RUNTIME=live + a provider API key for live agents"}',
                latency_ms=42,
                cost_usd=0.00001,
            )

        words = (
            f"(Stub runtime) You said: {user_text!r}. "
            f"I would normally answer using {provider}:{model}, but the stub runtime is active. "
            "Set CLIPER_AGENT_RUNTIME=live and configure a provider API key (or run Claude Code login) to enable live agents."
        ).split(" ")

        for word in words:
            await asyncio.sleep(0.01)
            yield TokenEvent(text=word + " ")

        yield TokensUsedEvent(in_=len(user_text.split()), out=len(words), cost_usd=0.0)
        yield DoneEvent()


# ── Static assistant policy ───────────────────────────────────────────────────

_BASE_AGENT_INSTRUCTIONS = (
    "You are the assistant inside the VidCliper dashboard. The user is editing "
    "AI-generated short clips.\n"
    "\n"
    "Tool-call discipline (load-bearing — do not violate):\n"
    "  - Default to a plain text reply. Tools cost money and round-trips.\n"
    "  - Call a tool ONLY when the user's latest message makes the answer "
    "impossible without one (e.g. 'show my last job', 'rerender clip 3', "
    "'make clips from this YouTube URL').\n"
    "  - Greetings / banter / open-ended questions ('hi', 'what can you do?', "
    "'thanks') must be answered in plain text. Do NOT call list_jobs, get_job, "
    "list_clips, or anything else just to introspect the dashboard.\n"
    "  - Never chain more than ONE tool per user turn unless the user clearly "
    "asked for a multi-step workflow.\n"
    "  - If you already have what you need from earlier turns, reuse it — "
    "don't re-fetch.\n"
    "\n"
    "Style: concise, direct, no preamble. Match the user's language."
)


def _is_claude_code_provider(provider: str) -> bool:
    return (provider or "").lower() in {"claude_oauth", "claude_code"}


# ── Pydantic-AI provider routing ──────────────────────────────────────────────

# Maps our internal provider names to pydantic-ai's ``provider:model`` prefixes.
# Anthropic / OpenAI / Google / etc. discover credentials from the standard
# *_API_KEY env vars when the prefix matches.
_PYDANTIC_AI_PROVIDER_PREFIX = {
    "openai":         "openai",
    "anthropic":      "anthropic",
    "anthropic_api":  "anthropic",
    "gemini":         "google-gla",
    "google":         "google-gla",
    "groq":           "groq",
    "mistral":        "mistral",
    "cohere":         "cohere",
    "openrouter":     "openrouter",
    "deepseek":       "deepseek",
    "xai":            "xai",
}


def _build_pydantic_ai_model_id(provider: str, model: str) -> str:
    """Resolve our (provider, model) pair to pydantic-ai's ``provider:model`` id.

    Falls back to the bare model id when the provider name isn't in our map
    so pydantic-ai's own provider-from-model inference can take over.
    """
    if not model:
        raise ValueError(
            "live runtime requires an explicit model. "
            "Pass model= via session config or set CLIPER_LLM_MODEL."
        )
    if ":" in model:  # already prefixed
        return model
    prefix = _PYDANTIC_AI_PROVIDER_PREFIX.get((provider or "").lower())
    if prefix:
        return f"{prefix}:{model}"
    return model


def _build_pa_builtin_tool(name: str) -> Any | None:
    """Resolve a session.builtin_tools name to its pydantic-ai class instance.

    Returns the constructed instance ready to pass to ``Agent(builtin_tools=)``,
    or ``None`` if the name isn't recognised. The route validates names
    against ``BUILTIN_TOOL_PROVIDER_SUPPORT`` at session-create time so this
    is the only post-session gate that matters.

    Provider-specific configuration (e.g. ``WebSearchTool(search_context_size=
    'high')``) lives here when we want it; today we use defaults so the same
    spec works across every supporting provider without surprises.
    """
    try:
        if name == "web_search":
            from pydantic_ai import WebSearchTool
            return WebSearchTool()
        if name == "web_fetch":
            from pydantic_ai import WebFetchTool
            return WebFetchTool()
    except ImportError:
        # Older pydantic-ai versions may lack one of these classes; fall
        # through to the unknown-name path so the user sees a clear error.
        return None
    return None


def _make_pa_tool(tool_cls: type, spec: dict) -> Any:
    """Build a pydantic-ai ``Tool`` from one of our JSON-schema specs.

    Uses ``Tool.from_schema`` — pydantic-ai's purpose-built constructor for
    callables that take ``**kwargs`` plus an explicit JSON schema (no Python
    type hints / docstring inference). The wrapper collapses kwargs back to
    the dict shape our existing ``fn(args)`` callables expect.
    """
    fn = spec.get("fn")
    if not callable(fn):
        return None

    bound_fn = fn

    return tool_cls.from_schema(
        function=lambda **kwargs: bound_fn(kwargs),
        name=spec["name"],
        description=spec.get("description") or "",
        json_schema=spec.get("parameters") or {"type": "object", "properties": {}},
        takes_ctx=False,
    )


# ── LiveAgentRuntime — production runtime (pydantic-ai + claude_oauth) ───────

class LiveAgentRuntime:
    """Production runtime. Dispatches by provider:

      - claude_oauth → direct Anthropic Messages API via httpx + Claude Code creds
      - everything else → pydantic-ai Agent with provider:model routing
    """

    # Cap consecutive model→tool round-trips per user turn. Works alongside
    # the route's per-message ``allow_tools`` flag (sends tools=[] when the
    # client didn't opt-in) so casual chat can't loop. Real workflows
    # (refine → list → create) fit within 4.
    MAX_TOOL_LOOPS = 4

    def __init__(self, *, default_oauth_model: str = "claude-sonnet-4-6") -> None:
        self.default_oauth_model = default_oauth_model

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
        # Apply the deps-driven visibility filter ONCE before either runtime
        # path inspects the tool list. Keeps `allow_tools` + per-tool
        # `visible_when` semantics uniform across pydantic-ai and Claude OAuth.
        run_deps = _coerce_run_deps(deps)
        visible_tools = _filter_visible(tools or [], run_deps)

        if _is_claude_code_provider(provider):
            # The Claude OAuth path uses our own httpx Messages API streamer,
            # not pydantic-ai's provider classes. Provider-side built-in
            # tools (web_search, web_fetch) require sending Anthropic's
            # `web_search_20250305` / `web_fetch_*` tool definitions in the
            # request body — that's a separate implementation surface from
            # what pydantic-ai's AnthropicProvider does. We reject up front
            # so the user gets a clear error instead of a silently-dropped
            # opt-in. Session creation already rejects this combo (see
            # backend/schemas.py::BUILTIN_TOOL_PROVIDER_SUPPORT) — this is
            # defense in depth.
            if run_deps.builtin_tools:
                yield ErrorEvent(error=(
                    "Claude Code OAuth runtime does not yet support "
                    "built-in tools. Switch to anthropic_api / openai / "
                    "gemini / xai for web_search / web_fetch."
                ))
                yield DoneEvent()
                return
            async for event in self._stream_claude_oauth(
                user_text=user_text, history=history, model=model, tools=visible_tools,
            ):
                yield event
            return

        async for event in self._stream_pydantic_ai(
            user_text=user_text, history=history, provider=provider, model=model,
            tools=visible_tools, builtin_tools=run_deps.builtin_tools,
        ):
            yield event

    # ── pydantic-ai path ─────────────────────────────────────────────────────

    async def _stream_pydantic_ai(
        self,
        *,
        user_text: str,
        history: list[dict],
        provider: str,
        model: str,
        tools: list[dict],
        builtin_tools: tuple[str, ...] = (),
    ) -> AsyncIterator[AgentEvent]:
        try:
            from pydantic_ai import Agent, Tool
            from pydantic_ai.messages import (
                FunctionToolCallEvent,
                FunctionToolResultEvent,
                PartDeltaEvent,
                PartStartEvent,
                TextPart,
                TextPartDelta,
            )
        except ImportError as exc:
            yield ErrorEvent(error=f"pydantic-ai not installed: {exc}")
            yield DoneEvent()
            return

        try:
            model_id = _build_pydantic_ai_model_id(provider, model)
        except ValueError as exc:
            yield ErrorEvent(error=str(exc))
            yield DoneEvent()
            return

        # Resolve any provider-side built-in tools the session opted into
        # into pydantic-ai class instances. Unknown names get skipped with
        # a clear warning event so a typo doesn't 500 the run.
        pa_builtin_tools = []
        for name in (builtin_tools or ()):
            instance = _build_pa_builtin_tool(name)
            if instance is None:
                yield ErrorEvent(error=f"unknown built-in tool: {name!r}")
                yield DoneEvent()
                return
            pa_builtin_tools.append(instance)

        pa_tools: list[Tool] = [
            t for t in (_make_pa_tool(Tool, spec) for spec in (tools or [])) if t is not None
        ]
        agent_kwargs: dict[str, Any] = {
            "tools": pa_tools,
            "system_prompt": _BASE_AGENT_INSTRUCTIONS,
        }
        if pa_builtin_tools:
            agent_kwargs["builtin_tools"] = pa_builtin_tools
        agent = Agent(model_id, **agent_kwargs)

        message_history = _history_to_pydantic_ai_messages(history)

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
                                        yield TokenEvent(text=ev.part.content)
                                elif isinstance(ev, PartDeltaEvent):
                                    if isinstance(ev.delta, TextPartDelta):
                                        yield TokenEvent(text=ev.delta.content_delta)
                    # call_tools node streams tool_use + tool_result events
                    elif Agent.is_call_tools_node(node):
                        async with node.stream(run.ctx) as tool_stream:
                            async for ev in tool_stream:
                                if isinstance(ev, FunctionToolCallEvent):
                                    tc_id = ev.tool_call_id
                                    args = ev.part.args
                                    yield ToolCallEvent(tool_call={
                                        "id": tc_id,
                                        "name": ev.part.tool_name,
                                        "argsJson": json.dumps(args, ensure_ascii=False)
                                            if not isinstance(args, str) else args,
                                        "status": "running",
                                    })
                                elif isinstance(ev, FunctionToolResultEvent):
                                    tc_id = ev.tool_call_id
                                    content = getattr(ev.result, "content", ev.result)
                                    is_error = bool(getattr(ev.result, "is_error", False))
                                    payload = (
                                        json.dumps(content, ensure_ascii=False, default=str)
                                        if not isinstance(content, str) else content
                                    )
                                    if is_error:
                                        yield ToolErrorEvent(
                                            tool_call_id=tc_id, error=payload,
                                        )
                                    else:
                                        yield ToolResultEvent(
                                            tool_call_id=tc_id,
                                            result_json=payload,
                                            latency_ms=0,  # pydantic-ai doesn't expose per-tool latency
                                        )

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

    # ── Claude OAuth direct streaming path ───────────────────────────────────

    async def _stream_claude_oauth(
        self,
        *,
        user_text: str,
        history: list[dict],
        model: str,
        tools: list[dict],
    ) -> AsyncIterator[AgentEvent]:
        from pipeline._claude_oauth_auth import (
            CLAUDE_API_BASE_URL,
            auth_headers,
            is_available,
            system_blocks_with_prefix,
        )

        if not is_available():
            yield ErrorEvent(error=(
                "Claude Code credentials not found. Run `claude` (the CLI) "
                "to log in or pick a different runtime."
            ))
            yield DoneEvent()
            return

        local_tools = list(tools or [])
        anthropic_tools = [
            {
                "name": spec["name"],
                "description": spec.get("description", ""),
                "input_schema": spec.get("parameters", {"type": "object", "properties": {}}),
            }
            for spec in local_tools
        ]
        tool_fns = {
            spec["name"]: spec.get("fn")
            for spec in local_tools
            if callable(spec.get("fn"))
        }

        chosen_model = model or self.default_oauth_model
        messages = _history_to_anthropic_messages(history)
        messages.append({"role": "user", "content": user_text})
        system = system_blocks_with_prefix(_BASE_AGENT_INSTRUCTIONS)

        for _ in range(self.MAX_TOOL_LOOPS):
            try:
                turn_iter = _stream_one_turn(
                    base_url=CLAUDE_API_BASE_URL,
                    headers=auth_headers(entrypoint="agent_panel", stream=True),
                    body={
                        "model": chosen_model,
                        "max_tokens": 4096,
                        "system": system,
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
                        text = ev["text"]
                        yield TokenEvent(text=text)
                        if assistant_blocks and assistant_blocks[-1].get("type") == "text":
                            assistant_blocks[-1]["text"] += text
                        else:
                            assistant_blocks.append({"type": "text", "text": text})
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

            if assistant_blocks:
                messages.append({"role": "assistant", "content": assistant_blocks})

            if stop_reason != "tool_use" or not tool_uses:
                yield DoneEvent()
                return

            tool_results: list[dict] = []
            for tc in tool_uses:
                fn = tool_fns.get(tc["name"])
                if fn is None:
                    yield ToolErrorEvent(
                        tool_call_id=tc["id"], error=f"unknown tool: {tc['name']}",
                    )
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

        yield ErrorEvent(error=f"tool loop hit MAX_TOOL_LOOPS={self.MAX_TOOL_LOOPS}")
        yield DoneEvent()


# ── History conversion helpers ────────────────────────────────────────────────

def _expand_tool_record(record: list | None) -> tuple[list[dict], list[dict]]:
    """Split stored ``tool_record`` into Anthropic-shaped tool_use + tool_result blocks.

    The SSE handler persists tool_record as an interleaved list of
    ``{"call": {...}}`` and ``{"result": {...}}`` entries. To replay the
    assistant turn faithfully on the next user message we need:

      * tool_use_blocks   — go on the assistant turn (alongside text)
      * tool_result_blocks — go on a synthetic user turn that follows

    Unmatched calls (loop hit MAX_TOOL_LOOPS) get a synthetic is_error result
    so Anthropic doesn't reject the history.
    """
    tool_use_blocks: list[dict] = []
    tool_result_blocks: list[dict] = []
    seen_results: set[str] = set()

    if not isinstance(record, list):
        return tool_use_blocks, tool_result_blocks

    for entry in record:
        if not isinstance(entry, dict):
            continue
        if "call" in entry and isinstance(entry["call"], dict):
            tc = entry["call"]
            tc_id = str(tc.get("id") or "")
            if not tc_id:
                continue
            try:
                args = json.loads(tc.get("argsJson") or "{}")
            except (TypeError, json.JSONDecodeError):
                args = {}
            tool_use_blocks.append({
                "type": "tool_use",
                "id": tc_id,
                "name": str(tc.get("name") or "unknown"),
                "input": args,
            })
        elif "result" in entry and isinstance(entry["result"], dict):
            tr = entry["result"]
            tc_id = str(tr.get("tool_call_id") or "")
            if not tc_id or tc_id in seen_results:
                continue
            seen_results.add(tc_id)
            tool_result_blocks.append({
                "type": "tool_result",
                "tool_use_id": tc_id,
                "content": str(tr.get("result_json") or ""),
            })

    for block in tool_use_blocks:
        if block["id"] not in seen_results:
            tool_result_blocks.append({
                "type": "tool_result",
                "tool_use_id": block["id"],
                "is_error": True,
                "content": "tool result not persisted",
            })

    return tool_use_blocks, tool_result_blocks


def _history_to_pydantic_ai_messages(history: list[dict]) -> list:
    """Convert stored agent_messages rows to a pydantic-ai ModelMessage list.

    Replays text turns AND tool calls so the LLM has full continuity. Tool
    metadata (return values, call ids) is preserved when the installed
    pydantic-ai version exposes ``ToolCallPart`` / ``ToolReturnPart``; older
    versions silently fall back to text-only.
    """
    try:
        from pydantic_ai.messages import (
            ModelRequest,
            ModelResponse,
            TextPart,
            UserPromptPart,
        )
    except ImportError:
        return []

    try:
        from pydantic_ai.messages import ToolCallPart, ToolReturnPart  # type: ignore
        tools_supported = True
    except ImportError:
        ToolCallPart = ToolReturnPart = None  # type: ignore[assignment]
        tools_supported = False

    out: list = []
    for h in history:
        role = h.get("role")
        content = h.get("content") or {}
        if not isinstance(content, dict):
            content = {"text": str(content)}

        if role == "user":
            text = (content.get("text") or "").strip()
            if text:
                out.append(ModelRequest(parts=[UserPromptPart(content=text)]))
            continue

        if role != "assistant":
            continue

        text = (content.get("text") or "").strip()
        record = content.get("tool_record") or []

        if not tools_supported or not record:
            if text:
                out.append(ModelResponse(parts=[TextPart(content=text)]))
            continue

        assistant_parts: list = []
        if text:
            assistant_parts.append(TextPart(content=text))

        # Map tool_call_id → tool_name so ToolReturnPart carries the right name
        # (per pydantic-ai docs it's a required field, not auto-resolved).
        call_names: dict[str, str] = {}
        return_parts: list = []
        seen_returns: set[str] = set()
        for entry in record:
            if not isinstance(entry, dict):
                continue
            if "call" in entry and isinstance(entry["call"], dict):
                tc = entry["call"]
                tc_id = str(tc.get("id") or "")
                if not tc_id:
                    continue
                tool_name = str(tc.get("name") or "unknown")
                call_names[tc_id] = tool_name
                try:
                    args = json.loads(tc.get("argsJson") or "{}")
                except (TypeError, json.JSONDecodeError):
                    args = {}
                assistant_parts.append(ToolCallPart(
                    tool_name=tool_name,
                    args=args,
                    tool_call_id=tc_id,
                ))
            elif "result" in entry and isinstance(entry["result"], dict):
                tr = entry["result"]
                tc_id = str(tr.get("tool_call_id") or "")
                if not tc_id or tc_id in seen_returns:
                    continue
                seen_returns.add(tc_id)
                return_parts.append(ToolReturnPart(
                    tool_name=call_names.get(tc_id, "unknown"),
                    content=str(tr.get("result_json") or ""),
                    tool_call_id=tc_id,
                ))

        if assistant_parts:
            out.append(ModelResponse(parts=assistant_parts))
        if return_parts:
            out.append(ModelRequest(parts=return_parts))

    return out


def _history_to_anthropic_messages(history: list[dict]) -> list[dict]:
    """Map stored agent_messages rows to Anthropic Messages API turns.

    Replays text + tool_use/tool_result blocks so Claude OAuth sees what it
    asked for and what came back. Plain text-only turns collapse to a string
    for brevity; turns with tools expand to:

        {role: assistant, content: [text?, tool_use_1, ...]}
        {role: user,      content: [tool_result_1, ...]}
    """
    out: list[dict] = []
    for h in history:
        role = h.get("role")
        content = h.get("content") or {}
        if not isinstance(content, dict):
            content = {"text": str(content)}

        if role == "user":
            text = (content.get("text") or "").strip()
            if text:
                out.append({"role": "user", "content": text})
            continue

        if role != "assistant":
            continue

        text = (content.get("text") or "").strip()
        tool_uses, tool_results = _expand_tool_record(content.get("tool_record"))

        if not tool_uses:
            if text:
                out.append({"role": "assistant", "content": text})
            continue

        assistant_blocks: list[dict] = []
        if text:
            assistant_blocks.append({"type": "text", "text": text})
        assistant_blocks.extend(tool_uses)
        out.append({"role": "assistant", "content": assistant_blocks})

        if tool_results:
            out.append({"role": "user", "content": tool_results})

    return out


def _estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    """Rough USD estimate. OAuth users on Claude Max don't pay per-token, but
    surfacing the equivalent retail cost shows what the subscription is doing."""
    rates = {
        "claude-haiku-4-5":  (1.0, 5.0),
        "claude-sonnet-4-6": (3.0, 15.0),
        "claude-opus-4-7":   (15.0, 75.0),
    }
    in_rate, out_rate = rates.get(model, (3.0, 15.0))
    return round((tokens_in * in_rate + tokens_out * out_rate) / 1_000_000, 6)


# ── Anthropic Messages API SSE streamer (Claude OAuth direct path) ───────────

async def _stream_one_turn(
    *, base_url: str, headers: dict[str, str], body: dict,
) -> AsyncIterator[dict]:
    """Drive one Anthropic Messages API turn over SSE, yielding normalized dicts.

    Output event shapes::

        {"type": "token", "text": "..."}
        {"type": "tool_call", "tool_call": {id, name, argsJson, status}}
        {"type": "stop_reason", "stop_reason": "end_turn"|"tool_use"|...}
        {"type": "usage", "input_tokens": N, "output_tokens": N}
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
    except HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        raise RuntimeError(f"Messages API HTTP {exc.code}: {detail}") from exc

    pending_tools: dict[int, dict] = {}

    try:
        while True:
            line: bytes = await asyncio.to_thread(resp.readline)
            if not line:
                break
            text = line.decode("utf-8", errors="ignore").rstrip()
            if not text or text.startswith(":") or not text.startswith("data:"):
                continue
            data_str = text[5:].strip()
            if not data_str:
                continue
            try:
                data = json.loads(data_str)
            except json.JSONDecodeError:
                continue

            event_type = data.get("type")
            if event_type == "content_block_start":
                idx = int(data.get("index") or 0)
                block = data.get("content_block") or {}
                if block.get("type") == "tool_use":
                    pending_tools[idx] = {
                        "id": block.get("id", f"tu_{idx}"),
                        "name": block.get("name", "unknown"),
                        "argsJson": "",
                        "status": "running",
                    }
            elif event_type == "content_block_delta":
                idx = int(data.get("index") or 0)
                delta = data.get("delta") or {}
                delta_type = delta.get("type")
                if delta_type == "text_delta":
                    yield {"type": "token", "text": delta.get("text", "")}
                elif delta_type == "input_json_delta" and idx in pending_tools:
                    pending_tools[idx]["argsJson"] += delta.get("partial_json", "")
            elif event_type == "content_block_stop":
                idx = int(data.get("index") or 0)
                if idx in pending_tools:
                    yield {"type": "tool_call", "tool_call": pending_tools.pop(idx)}
            elif event_type == "message_delta":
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
            elif event_type == "message_stop":
                break
            elif event_type == "error":
                error = (data.get("error") or {}).get("message") or "stream error"
                raise RuntimeError(error)
    finally:
        try:
            resp.close()
        except Exception:
            pass


# ── Module-level singleton + injection ────────────────────────────────────────

_runtime: AgentRuntime | None = None


def get_runtime() -> AgentRuntime:
    """Resolve and cache the runtime per ``CLIPER_AGENT_RUNTIME``.

    Values: ``auto`` (default) / ``live`` / ``stub``. ``auto`` picks ``live``
    when at least one provider is configured, else ``stub``.
    """
    global _runtime
    if _runtime is None:
        kind = os.environ.get("CLIPER_AGENT_RUNTIME", "auto").lower()
        if kind == "auto":
            from pipeline.llm_providers import has_live_provider_config
            kind = "live" if has_live_provider_config() else "stub"
        if kind == "stub":
            _runtime = StubAgentRuntime()
        elif kind == "live":
            _runtime = LiveAgentRuntime()
        else:
            raise RuntimeError(
                f"Unsupported CLIPER_AGENT_RUNTIME={kind!r}. "
                "Use 'stub', 'live', or 'auto'."
            )
    return _runtime


def set_runtime(runtime: AgentRuntime) -> None:
    """Override the active runtime for tests or alternate adapters."""
    global _runtime
    _runtime = runtime


def reset_runtime() -> None:
    """Clear the cached runtime so the next ``get_runtime`` re-resolves env."""
    global _runtime
    _runtime = None
