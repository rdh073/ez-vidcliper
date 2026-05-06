"""Agent runtime - Protocol + stub + LangGraph production adapter.

The route layer consumes an ``AgentRuntime`` as an async stream of small
events. The production runtime uses LangGraph to own the agent loop:

1. call the selected LLM provider
2. conditionally execute dashboard tools
3. feed tool results back into the next model turn
4. stop when the model returns a plain assistant answer

Selection precedence:

1. ``set_runtime(...)`` - programmatic injection for tests / DI
2. ``CLIPER_AGENT_RUNTIME`` - ``auto`` (default) | ``langgraph`` | ``stub``
3. ``auto`` - picks ``langgraph`` when a live provider is configured, else ``stub``
"""
from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal, Protocol, TypedDict, runtime_checkable
from uuid import uuid4


# Event taxonomy (mirrors frontend types.ts AgentEvent)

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
    in_: int = 0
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


# Protocol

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


class StubAgentRuntime:
    """Scripted runtime for local UI development without live LLM credentials."""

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
                result_json='{"stub": true, "note": "set CLIPER_AGENT_RUNTIME=langgraph for live agents"}',
                latency_ms=42,
                cost_usd=0.00001,
            )

        words = (
            f"(Stub runtime) You said: {user_text!r}. "
            f"I would normally answer using {provider}:{model}, but the stub runtime is active. "
            "Set CLIPER_AGENT_RUNTIME=langgraph and install langgraph to enable live agents."
        ).split(" ")

        for word in words:
            await asyncio.sleep(0.01)
            yield TokenEvent(text=word + " ")

        yield TokensUsedEvent(in_=len(user_text.split()), out=len(words), cost_usd=0.0)
        yield DoneEvent()


# Static assistant policy and per-turn tool context

_BASE_AGENT_INSTRUCTIONS = (
    "You are the assistant inside the VidCliper dashboard. The user is editing "
    "AI-generated short clips.\n"
    "\n"
    "Tool-call discipline:\n"
    "  - Default to a plain text reply. Tools cost money and round-trips.\n"
    "  - Call a tool only when the user's latest message makes the answer "
    "impossible without one, for example 'show my last job', 'rerender clip 3', "
    "or 'make clips from this YouTube URL'.\n"
    "  - Greetings, banter, and open-ended questions such as 'hi', "
    "'what can you do?', or 'thanks' must be answered in plain text.\n"
    "  - Never chain more than one tool per user turn unless the user clearly "
    "asked for a multi-step workflow.\n"
    "  - If you already have what you need from earlier turns, reuse it.\n"
    "\n"
    "Style: concise, direct, no preamble. Match the user's language."
)


@dataclass(frozen=True)
class ToolRuntimeContext:
    """Per-turn tool metadata kept separate from static assistant policy."""

    registry: list[dict]
    executable: list[dict]

    @classmethod
    def from_runtime(cls, *, tools: list[dict], deps: Any | None = None) -> "ToolRuntimeContext":
        executable = [spec for spec in (tools or []) if isinstance(spec, dict)]
        registry = _tool_registry_from_deps(deps) or executable
        return cls(registry=registry, executable=executable)

    @property
    def execution_enabled(self) -> bool:
        return bool(self.executable)

    @property
    def entries(self) -> list[tuple[str, str]]:
        return _tool_registry_entries(self.registry)

    def system_block(self) -> str:
        entries = self.entries
        if not entries:
            return ""

        lines = "\n".join(
            f"  - {name}: {description}" if description else f"  - {name}"
            for name, description in entries
        )
        status = "enabled" if self.execution_enabled else "disabled"
        return (
            "Tool registry context for this turn:\n"
            f"- Tool execution is {status}.\n"
            f"- There are {len(entries)} registered backend tools.\n"
            "Tools:\n"
            f"{lines}\n"
            "Use this context to answer tool inventory questions. Do not invent "
            "unlisted tools. If execution is disabled, describe tools only; do not "
            "try to call them."
        )


def _tool_registry_from_deps(deps: Any | None) -> list[dict]:
    if not isinstance(deps, dict):
        return []
    registry = deps.get("tool_registry")
    if not isinstance(registry, list):
        return []
    return [spec for spec in registry if isinstance(spec, dict)]


def _tool_registry_entries(registry: list[dict]) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    seen: set[str] = set()
    for spec in registry:
        name = str(spec.get("name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        description = " ".join(str(spec.get("description") or "").split())
        entries.append((name, description))
    return entries


def _is_claude_code_provider(provider: str) -> bool:
    return (provider or "").lower() in {"claude_oauth", "claude_code"}


# LangGraph production runtime

class _LangGraphState(TypedDict, total=False):
    messages: list[dict]
    tool_uses: list[dict]
    stop_reason: str | None
    loop_count: int
    executed_tool_signatures: list[str]


class LangGraphAgentRuntime:
    """Production runtime that uses LangGraph for the model/tool loop."""

    MAX_TOOL_LOOPS = 4

    def __init__(self, model: str = "claude-sonnet-4-6") -> None:
        self.default_model = model
        try:
            import langgraph.graph  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "langgraph is required for runtime='langgraph'. "
                "Install with: pip install langgraph"
            ) from exc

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
        if not _is_claude_code_provider(provider):
            async for event in _stream_generic_provider_graph(
                user_text=user_text,
                history=history,
                provider=provider,
                model=model,
                tools=tools,
                deps=deps,
                max_tool_loops=self.MAX_TOOL_LOOPS,
            ):
                yield event
            return

        from pipeline._claude_oauth_auth import (
            CLAUDE_API_BASE_URL,
            auth_headers,
            is_available,
            system_blocks_with_prefix,
        )

        if not is_available():
            yield ErrorEvent(error=(
                "Claude Code credentials not found. Run `claude` to log in, "
                "then restart the dashboard."
            ))
            yield DoneEvent()
            return

        local_tools = list(tools or [])
        tool_context = ToolRuntimeContext.from_runtime(tools=local_tools, deps=deps)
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
        tool_result_policies = _tool_result_policies(local_tools)
        chosen_model = model or self.default_model
        system = system_blocks_with_prefix(
            _BASE_AGENT_INSTRUCTIONS,
            tool_context.system_block(),
        )
        messages = _history_to_anthropic_messages(history)
        messages.append({"role": "user", "content": user_text})

        try:
            graph = _build_claude_oauth_graph(
                base_url=CLAUDE_API_BASE_URL,
                headers=auth_headers(entrypoint="agent_panel", stream=True),
                model=chosen_model,
                system=system,
                anthropic_tools=anthropic_tools,
                tool_fns=tool_fns,
                tool_result_policies=tool_result_policies,
                max_tool_loops=self.MAX_TOOL_LOOPS,
            )
            async for chunk in graph.astream(
                {"messages": messages, "loop_count": 0},
                stream_mode="custom",
                version="v2",
            ):
                event = _event_from_custom_payload(_custom_payload(chunk), chosen_model)
                if event is not None:
                    yield event
        except Exception as exc:  # noqa: BLE001
            yield ErrorEvent(error=str(exc))
            yield DoneEvent()
            return

        yield DoneEvent()


async def _stream_generic_provider_graph(
    *,
    user_text: str,
    history: list[dict],
    provider: str,
    model: str,
    tools: list[dict],
    deps: Any | None,
    max_tool_loops: int,
) -> AsyncIterator[AgentEvent]:
    """Run non-Claude providers through the same LangGraph event contract.

    The provider registry exposes simple ``prompt -> text`` callables, not
    provider-native tool APIs. For those providers we use a small JSON command
    protocol inside the graph and keep local tool execution deterministic.
    """
    try:
        from pipeline.llm_providers import get_provider

        provider_arg = None if (provider or "").lower() == "auto" else provider or None
        provider_call = get_provider(provider_arg)
    except Exception as exc:  # noqa: BLE001
        yield ErrorEvent(error=f"LLM provider unavailable: {exc}")
        yield DoneEvent()
        return

    local_tools = list(tools or [])
    tool_context = ToolRuntimeContext.from_runtime(tools=local_tools, deps=deps)
    tool_fns = {
        spec["name"]: spec.get("fn")
        for spec in local_tools
        if callable(spec.get("fn"))
    }
    tool_result_policies = _tool_result_policies(local_tools)
    chosen_model = model or ""
    system_text = "\n\n".join(
        block for block in (_BASE_AGENT_INSTRUCTIONS, tool_context.system_block()) if block
    )
    messages = _history_to_plain_messages(history)
    messages.append({"role": "user", "content": user_text})

    try:
        graph = _build_generic_provider_graph(
            provider_call=provider_call,
            provider_name=provider,
            model=chosen_model,
            system_text=system_text,
            tool_specs=local_tools,
            tool_fns=tool_fns,
            tool_result_policies=tool_result_policies,
            max_tool_loops=max_tool_loops,
        )
        async for chunk in graph.astream(
            {"messages": messages, "loop_count": 0},
            stream_mode="custom",
            version="v2",
        ):
            event = _event_from_custom_payload(_custom_payload(chunk), chosen_model)
            if event is not None:
                yield event
    except Exception as exc:  # noqa: BLE001
        yield ErrorEvent(error=str(exc))
        yield DoneEvent()
        return

    yield DoneEvent()


def _build_generic_provider_graph(
    *,
    provider_call: Any,
    provider_name: str,
    model: str,
    system_text: str,
    tool_specs: list[dict],
    tool_fns: dict[str, Any],
    tool_result_policies: dict[str, str],
    max_tool_loops: int,
):
    from langgraph.config import get_stream_writer
    from langgraph.graph import END, START, StateGraph

    async def call_model(state: _LangGraphState) -> _LangGraphState:
        writer = get_stream_writer()
        prompt = _generic_provider_prompt(
            provider_name=provider_name,
            system_text=system_text,
            messages=state.get("messages", []),
            tool_specs=tool_specs,
            tool_execution_enabled=bool(tool_fns),
        )
        raw = await asyncio.to_thread(provider_call, prompt, model or None)
        text = str(raw or "").strip()

        messages = list(state.get("messages", []))
        if not tool_fns:
            writer({"event": "token", "text": text})
            if text:
                messages.append({"role": "assistant", "content": text})
            return {
                "messages": messages,
                "tool_uses": [],
                "stop_reason": "end_turn",
                "loop_count": int(state.get("loop_count") or 0) + 1,
            }

        answer, tool_call = _parse_generic_provider_reply(text)
        if tool_call is None:
            final_text = answer or text
            writer({"event": "token", "text": final_text})
            if final_text:
                messages.append({"role": "assistant", "content": final_text})
            return {
                "messages": messages,
                "tool_uses": [],
                "stop_reason": "end_turn",
                "loop_count": int(state.get("loop_count") or 0) + 1,
            }

        signatures = list(state.get("executed_tool_signatures") or [])
        signature = _tool_call_signature(tool_call)
        if signature in signatures:
            final_text = _final_text_from_tool_history(messages)
            if not final_text:
                final_text = _duplicate_tool_message(tool_call)
            writer({"event": "token", "text": final_text})
            messages.append({"role": "assistant", "content": final_text})
            return {
                "messages": messages,
                "tool_uses": [],
                "stop_reason": "end_turn",
                "loop_count": int(state.get("loop_count") or 0) + 1,
                "executed_tool_signatures": signatures,
            }

        writer({"event": "tool_call", "tool_call": tool_call})
        messages.append({
            "role": "assistant",
            "content": f"Tool request: {tool_call['name']} {tool_call['argsJson']}",
        })
        return {
            "messages": messages,
            "tool_uses": [tool_call],
            "stop_reason": "tool_use",
            "loop_count": int(state.get("loop_count") or 0) + 1,
        }

    async def run_tools(state: _LangGraphState) -> _LangGraphState:
        writer = get_stream_writer()
        messages = list(state.get("messages", []))
        signatures = list(state.get("executed_tool_signatures") or [])

        for tool_call in state.get("tool_uses", []):
            tool_call_id = str(tool_call.get("id") or "")
            tool_name = str(tool_call.get("name") or "")
            fn = tool_fns.get(tool_name)
            args = _parse_tool_args(tool_call.get("argsJson"))
            signature = _tool_call_signature(tool_call)

            if fn is None:
                error = f"unknown tool: {tool_name}"
                writer({"event": "tool_error", "tool_call_id": tool_call_id, "error": error})
                messages.append({
                    "role": "tool",
                    "content": f"{tool_name} error: {error}",
                })
                continue

            start = asyncio.get_event_loop().time()
            try:
                result = await asyncio.to_thread(fn, args)
                latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)
                result_json = json.dumps(result, ensure_ascii=False, default=str)
                writer({
                    "event": "tool_result",
                    "tool_call_id": tool_call_id,
                    "result_json": result_json,
                    "latency_ms": latency_ms,
                })
                messages.append({
                    "role": "tool",
                    "content": f"{tool_name} result: {result_json}",
                })
                if signature not in signatures:
                    signatures.append(signature)
                if tool_result_policies.get(tool_name) == "final_answer" and not _is_tool_error(result):
                    final_text = _tool_result_text(tool_name, result_json)
                    if final_text:
                        writer({"event": "token", "text": final_text})
                        messages.append({"role": "assistant", "content": final_text})
                        return {
                            "messages": messages,
                            "tool_uses": [],
                            "stop_reason": "end_turn",
                            "executed_tool_signatures": signatures,
                        }
            except Exception as exc:  # noqa: BLE001
                writer({
                    "event": "tool_error",
                    "tool_call_id": tool_call_id,
                    "error": str(exc),
                })
                messages.append({
                    "role": "tool",
                    "content": f"{tool_name} error: {exc}",
                })

        return {"messages": messages, "tool_uses": [], "executed_tool_signatures": signatures}

    async def tool_loop_error(state: _LangGraphState) -> _LangGraphState:
        writer = get_stream_writer()
        error = f"tool loop hit MAX_TOOL_LOOPS={max_tool_loops}"
        final_text = (
            _final_text_from_tool_history(state.get("messages", []))
            or f"{error}. I stopped before repeating more tools."
        )
        for tool_call in state.get("tool_uses", []):
            writer({
                "event": "tool_error",
                "tool_call_id": str(tool_call.get("id") or ""),
                "error": error,
            })
        writer({"event": "token", "text": final_text})
        writer({
            "event": "error",
            "error": error,
        })
        messages = list(state.get("messages", []))
        messages.append({
            "role": "assistant",
            "content": final_text,
        })
        return {"messages": messages, "tool_uses": []}

    def next_after_model(state: _LangGraphState) -> str:
        if state.get("stop_reason") == "tool_use" and state.get("tool_uses"):
            if int(state.get("loop_count") or 0) >= max_tool_loops:
                return "tool_loop_error"
            return "run_tools"
        return END

    builder = StateGraph(_LangGraphState)
    builder.add_node("call_model", call_model)
    builder.add_node("run_tools", run_tools)
    builder.add_node("tool_loop_error", tool_loop_error)
    builder.add_edge(START, "call_model")
    builder.add_conditional_edges("call_model", next_after_model)
    builder.add_conditional_edges("run_tools", lambda state: END if state.get("stop_reason") == "end_turn" else "call_model")
    builder.add_edge("tool_loop_error", END)
    return builder.compile()


def _build_claude_oauth_graph(
    *,
    base_url: str,
    headers: dict[str, str],
    model: str,
    system: list[dict],
    anthropic_tools: list[dict],
    tool_fns: dict[str, Any],
    tool_result_policies: dict[str, str],
    max_tool_loops: int,
):
    from langgraph.config import get_stream_writer
    from langgraph.graph import END, START, StateGraph

    async def call_model(state: _LangGraphState) -> _LangGraphState:
        writer = get_stream_writer()
        turn_iter = _stream_one_turn(
            base_url=base_url,
            headers=headers,
            body={
                "model": model,
                "max_tokens": 4096,
                "system": system,
                "messages": state.get("messages", []),
                "tools": anthropic_tools,
                "stream": True,
            },
        )

        tool_uses: list[dict] = []
        assistant_blocks: list[dict] = []
        stop_reason: str | None = None
        duplicate_tool_text = ""
        signatures = list(state.get("executed_tool_signatures") or [])

        async for payload in turn_iter:
            kind = payload.get("type")
            if kind == "token":
                text = payload.get("text", "")
                writer({"event": "token", "text": text})
                if assistant_blocks and assistant_blocks[-1].get("type") == "text":
                    assistant_blocks[-1]["text"] += text
                else:
                    assistant_blocks.append({"type": "text", "text": text})
            elif kind == "tool_call":
                tool_call = payload["tool_call"]
                signature = _tool_call_signature(tool_call)
                if signature in signatures:
                    duplicate_tool_text = _final_text_from_tool_history(state.get("messages", []))
                    if not duplicate_tool_text:
                        duplicate_tool_text = _duplicate_tool_message(tool_call)
                    writer({"event": "token", "text": duplicate_tool_text})
                    assistant_blocks.append({"type": "text", "text": duplicate_tool_text})
                    stop_reason = "end_turn"
                    continue
                tool_uses.append(tool_call)
                assistant_blocks.append({
                    "type": "tool_use",
                    "id": tool_call["id"],
                    "name": tool_call["name"],
                    "input": _parse_tool_args(tool_call.get("argsJson")),
                })
                writer({"event": "tool_call", "tool_call": tool_call})
            elif kind == "stop_reason":
                if not duplicate_tool_text:
                    stop_reason = payload.get("stop_reason")
            elif kind == "usage":
                writer({
                    "event": "tokens_used",
                    "in": int(payload.get("input_tokens") or 0),
                    "out": int(payload.get("output_tokens") or 0),
                })

        messages = list(state.get("messages", []))
        if assistant_blocks:
            messages.append({"role": "assistant", "content": assistant_blocks})

        return {
            "messages": messages,
            "tool_uses": [] if duplicate_tool_text else tool_uses,
            "stop_reason": "end_turn" if duplicate_tool_text else stop_reason,
            "loop_count": int(state.get("loop_count") or 0) + 1,
            "executed_tool_signatures": signatures,
        }

    async def run_tools(state: _LangGraphState) -> _LangGraphState:
        writer = get_stream_writer()
        tool_results: list[dict] = []
        signatures = list(state.get("executed_tool_signatures") or [])

        for tool_call in state.get("tool_uses", []):
            tool_call_id = str(tool_call.get("id") or "")
            tool_name = str(tool_call.get("name") or "")
            fn = tool_fns.get(tool_name)
            if fn is None:
                error = f"unknown tool: {tool_name}"
                writer({"event": "tool_error", "tool_call_id": tool_call_id, "error": error})
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call_id,
                    "is_error": True,
                    "content": error,
                })
                continue

            args = _parse_tool_args(tool_call.get("argsJson"))
            signature = _tool_call_signature(tool_call)
            start = asyncio.get_event_loop().time()
            try:
                result = await asyncio.to_thread(fn, args)
                latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)
                result_json = json.dumps(result, ensure_ascii=False, default=str)
                writer({
                    "event": "tool_result",
                    "tool_call_id": tool_call_id,
                    "result_json": result_json,
                    "latency_ms": latency_ms,
                })
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call_id,
                    "content": result_json,
                })
                if signature not in signatures:
                    signatures.append(signature)
                if tool_result_policies.get(tool_name) == "final_answer" and not _is_tool_error(result):
                    final_text = _tool_result_text(tool_name, result_json)
                    if final_text:
                        writer({"event": "token", "text": final_text})
                        messages = list(state.get("messages", []))
                        if tool_results:
                            messages.append({"role": "user", "content": tool_results})
                        messages.append({"role": "assistant", "content": [{"type": "text", "text": final_text}]})
                        return {
                            "messages": messages,
                            "tool_uses": [],
                            "stop_reason": "end_turn",
                            "executed_tool_signatures": signatures,
                        }
            except Exception as exc:  # noqa: BLE001
                writer({
                    "event": "tool_error",
                    "tool_call_id": tool_call_id,
                    "error": str(exc),
                })
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call_id,
                    "is_error": True,
                    "content": str(exc),
                })

        messages = list(state.get("messages", []))
        if tool_results:
            messages.append({"role": "user", "content": tool_results})
        return {"messages": messages, "tool_uses": [], "executed_tool_signatures": signatures}

    async def tool_loop_error(state: _LangGraphState) -> _LangGraphState:
        writer = get_stream_writer()
        error = f"tool loop hit MAX_TOOL_LOOPS={max_tool_loops}"
        final_text = (
            _final_text_from_tool_history(state.get("messages", []))
            or f"{error}. I stopped before repeating more tools."
        )
        for tool_call in state.get("tool_uses", []):
            writer({
                "event": "tool_error",
                "tool_call_id": str(tool_call.get("id") or ""),
                "error": error,
            })
        writer({"event": "token", "text": final_text})
        writer({
            "event": "error",
            "error": error,
        })
        messages = list(state.get("messages", []))
        messages.append({
            "role": "assistant",
            "content": final_text,
        })
        return {"messages": messages, "tool_uses": []}

    def next_after_model(state: _LangGraphState) -> str:
        if state.get("stop_reason") == "tool_use" and state.get("tool_uses"):
            if int(state.get("loop_count") or 0) >= max_tool_loops:
                return "tool_loop_error"
            return "run_tools"
        return END

    builder = StateGraph(_LangGraphState)
    builder.add_node("call_model", call_model)
    builder.add_node("run_tools", run_tools)
    builder.add_node("tool_loop_error", tool_loop_error)
    builder.add_edge(START, "call_model")
    builder.add_conditional_edges("call_model", next_after_model)
    builder.add_conditional_edges("run_tools", lambda state: END if state.get("stop_reason") == "end_turn" else "call_model")
    builder.add_edge("tool_loop_error", END)
    return builder.compile()


def _custom_payload(chunk: Any) -> dict:
    if isinstance(chunk, tuple) and len(chunk) == 2:
        mode, payload = chunk
        return payload if mode == "custom" and isinstance(payload, dict) else {}
    if isinstance(chunk, dict) and chunk.get("type") == "custom":
        payload = chunk.get("data")
        return payload if isinstance(payload, dict) else {}
    return chunk if isinstance(chunk, dict) else {}


def _event_from_custom_payload(payload: dict, model: str) -> AgentEvent | None:
    kind = payload.get("event")
    if kind == "token":
        return TokenEvent(text=str(payload.get("text") or ""))
    if kind == "tool_call":
        return ToolCallEvent(tool_call=payload.get("tool_call") or {})
    if kind == "tool_result":
        return ToolResultEvent(
            tool_call_id=str(payload.get("tool_call_id") or ""),
            result_json=str(payload.get("result_json") or ""),
            latency_ms=int(payload.get("latency_ms") or 0),
        )
    if kind == "tool_error":
        return ToolErrorEvent(
            tool_call_id=str(payload.get("tool_call_id") or ""),
            error=str(payload.get("error") or ""),
        )
    if kind == "tokens_used":
        tokens_in = int(payload.get("in") or 0)
        tokens_out = int(payload.get("out") or 0)
        return TokensUsedEvent(
            in_=tokens_in,
            out=tokens_out,
            cost_usd=_estimate_cost(model, tokens_in, tokens_out),
        )
    if kind == "error":
        return ErrorEvent(error=str(payload.get("error") or "agent error"))
    return None


def _parse_tool_args(raw: Any) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _generic_provider_prompt(
    *,
    provider_name: str,
    system_text: str,
    messages: list[dict],
    tool_specs: list[dict],
    tool_execution_enabled: bool,
) -> str:
    parts = [
        system_text,
        f"Active provider: {provider_name or 'auto'}.",
        "Conversation:",
        _plain_conversation(messages),
    ]

    if tool_execution_enabled:
        parts.extend([
            "Executable tools for this turn:",
            _generic_tool_catalog(tool_specs),
            (
                "Return STRICT JSON only. To answer without a tool, return "
                "{\"answer\":\"...\",\"tool_call\":null}. To call one tool, return "
                "{\"answer\":null,\"tool_call\":{\"name\":\"tool_name\",\"args\":{...}}}. "
                "Call at most one tool now. Use only listed tool names."
            ),
        ])
    else:
        parts.append("Tool execution is disabled for this turn. Reply in plain text.")

    return "\n\n".join(part for part in parts if part)


def _plain_conversation(messages: list[dict]) -> str:
    lines: list[str] = []
    for message in messages[-12:]:
        role = str(message.get("role") or "user")
        content = message.get("content")
        if isinstance(content, (list, dict)):
            text = json.dumps(content, ensure_ascii=False, default=str)
        else:
            text = str(content or "")
        if text.strip():
            lines.append(f"{role}: {text.strip()}")
    return "\n".join(lines) or "(empty)"


def _generic_tool_catalog(tool_specs: list[dict]) -> str:
    rows: list[str] = []
    for spec in tool_specs:
        name = str(spec.get("name") or "").strip()
        if not name:
            continue
        description = " ".join(str(spec.get("description") or "").split())
        schema = spec.get("parameters") or {"type": "object", "properties": {}}
        rows.append(
            f"- {name}: {description}\n"
            f"  args_schema: {json.dumps(schema, ensure_ascii=False, default=str)}"
        )
    return "\n".join(rows) or "(none)"


def _tool_result_policies(tool_specs: list[dict]) -> dict[str, str]:
    policies: dict[str, str] = {}
    for spec in tool_specs:
        name = str(spec.get("name") or "").strip()
        policy = str(spec.get("result_policy") or "").strip()
        if name and policy:
            policies[name] = policy
    return policies


def _tool_call_signature(tool_call: dict) -> str:
    """Stable per-turn identity for idempotent tool execution."""
    name = str(tool_call.get("name") or "").strip()
    args = _parse_tool_args(tool_call.get("argsJson"))
    args_json = json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)
    return f"{name}:{args_json}"


def _is_tool_error(result: Any) -> bool:
    return isinstance(result, dict) and bool(result.get("error"))


def _final_text_from_tool_history(messages: list[dict]) -> str:
    """Project the latest successful tool result into user-facing text."""
    for tool_name, result_json in reversed(_tool_results_from_messages(messages)):
        text = _tool_result_text(tool_name, result_json)
        if text:
            return text
    return ""


def _tool_results_from_messages(messages: list[dict]) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    tool_names_by_id: dict[str, str] = {}

    for message in messages:
        role = str(message.get("role") or "")
        content = message.get("content")

        if role == "assistant" and isinstance(content, list):
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                tool_id = str(block.get("id") or "")
                tool_name = str(block.get("name") or "")
                if tool_id and tool_name:
                    tool_names_by_id[tool_id] = tool_name

        if role == "tool" and isinstance(content, str):
            tool_name, separator, result_json = content.partition(" result: ")
            if separator and result_json.strip():
                results.append((tool_name.strip(), result_json.strip()))

        if role == "user" and isinstance(content, list):
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_result":
                    continue
                if block.get("is_error"):
                    continue
                tool_id = str(block.get("tool_use_id") or "")
                result_json = str(block.get("content") or "").strip()
                if result_json:
                    results.append((tool_names_by_id.get(tool_id, "tool"), result_json))

    return results


def _tool_result_text(tool_name: str, result_json: str) -> str:
    try:
        payload = json.loads(result_json)
    except (TypeError, json.JSONDecodeError):
        return result_json.strip()

    if isinstance(payload, dict):
        if payload.get("error"):
            return str(payload["error"]).strip()
        if payload.get("summary"):
            return str(payload["summary"]).strip()
        if payload.get("reply"):
            return str(payload["reply"]).strip()
        if payload.get("videoId"):
            title = str(payload.get("title") or "").strip()
            video_id = str(payload.get("videoId") or "").strip()
            status = str(payload.get("message") or "Video ingested").strip()
            title_line = f": {title}" if title else ""
            return f"{status}{title_line}\nVideo ID: {video_id}"

    if isinstance(payload, (dict, list)):
        return json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    return str(payload).strip()


def _duplicate_tool_message(tool_call: dict) -> str:
    name = str(tool_call.get("name") or "tool").strip() or "tool"
    return (
        f"I already ran {name} with those arguments in this turn. "
        "I stopped instead of repeating the same tool call."
    )


def _parse_generic_provider_reply(raw: str) -> tuple[str, dict | None]:
    text = (raw or "").strip()
    payload_text = _extract_json_object(text)
    if payload_text is None:
        return text, None

    try:
        payload = json.loads(payload_text)
    except json.JSONDecodeError:
        return text, None
    if not isinstance(payload, dict):
        return text, None

    answer = str(payload.get("answer") or "").strip()
    raw_call = payload.get("tool_call")
    if not isinstance(raw_call, dict):
        return answer, None

    name = str(raw_call.get("name") or "").strip()
    if not name:
        return answer, None
    args = raw_call.get("args")
    if not isinstance(args, dict):
        args = {}
    return answer, {
        "id": f"tu_{uuid4().hex[:8]}",
        "name": name,
        "argsJson": json.dumps(args, ensure_ascii=False, default=str),
        "status": "running",
    }


def _extract_json_object(text: str) -> str | None:
    import re

    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    if text.startswith("{") and text.endswith("}"):
        return text
    match = re.search(r"\{.*\}", text, re.DOTALL)
    return match.group(0) if match else None


# History and Anthropic transport helpers

def _expand_tool_record(record: list | None) -> tuple[list[dict], list[dict]]:
    """Split stored SSE tool records into Anthropic tool_use/tool_result blocks."""
    tool_use_blocks: list[dict] = []
    tool_result_blocks: list[dict] = []
    seen_results: set[str] = set()

    if not isinstance(record, list):
        return tool_use_blocks, tool_result_blocks

    for entry in record:
        if not isinstance(entry, dict):
            continue
        if "call" in entry and isinstance(entry["call"], dict):
            tool_call = entry["call"]
            tool_call_id = str(tool_call.get("id") or "")
            if not tool_call_id:
                continue
            tool_use_blocks.append({
                "type": "tool_use",
                "id": tool_call_id,
                "name": str(tool_call.get("name") or "unknown"),
                "input": _parse_tool_args(tool_call.get("argsJson")),
            })
        elif "result" in entry and isinstance(entry["result"], dict):
            result = entry["result"]
            tool_call_id = str(result.get("tool_call_id") or "")
            if not tool_call_id or tool_call_id in seen_results:
                continue
            seen_results.add(tool_call_id)
            tool_result_blocks.append({
                "type": "tool_result",
                "tool_use_id": tool_call_id,
                "content": str(result.get("result_json") or ""),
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


def _history_to_anthropic_messages(history: list[dict]) -> list[dict]:
    """Map stored agent_messages rows to Anthropic Messages API turns."""
    out: list[dict] = []
    for message in history:
        role = message.get("role")
        content = message.get("content") or {}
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


def _history_to_plain_messages(history: list[dict]) -> list[dict]:
    out: list[dict] = []
    for message in history:
        role = str(message.get("role") or "").strip()
        if role not in {"user", "assistant"}:
            continue
        content = message.get("content") or {}
        if isinstance(content, dict):
            text = str(content.get("text") or "").strip()
        else:
            text = str(content).strip()
        if text:
            out.append({"role": role, "content": text})
    return out


def _estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    rates = {
        "claude-haiku-4-5": (1.0, 5.0),
        "claude-sonnet-4-6": (3.0, 15.0),
        "claude-opus-4-7": (15.0, 75.0),
    }
    in_rate, out_rate = rates.get(model, (3.0, 15.0))
    return round((tokens_in * in_rate + tokens_out * out_rate) / 1_000_000, 6)


async def _stream_one_turn(
    *, base_url: str, headers: dict[str, str], body: dict,
) -> AsyncIterator[dict]:
    """Drive one Anthropic Messages API turn over SSE, yielding normalized dicts."""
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


# Module-level singleton + injection

_runtime: AgentRuntime | None = None


def get_runtime() -> AgentRuntime:
    """Resolve and cache the runtime per ``CLIPER_AGENT_RUNTIME``."""
    global _runtime
    if _runtime is None:
        kind = os.environ.get("CLIPER_AGENT_RUNTIME", "auto").lower()
        if kind == "auto":
            from pipeline.llm_providers import has_live_provider_config
            kind = "langgraph" if has_live_provider_config() else "stub"
        if kind == "stub":
            _runtime = StubAgentRuntime()
        elif kind == "langgraph":
            _runtime = LangGraphAgentRuntime()
        else:
            raise RuntimeError(
                "Unsupported CLIPER_AGENT_RUNTIME. Use 'stub', 'langgraph', or 'auto'."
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
