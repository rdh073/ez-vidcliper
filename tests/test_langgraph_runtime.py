"""Tests for the LangGraph-backed dashboard agent runtime."""
from __future__ import annotations

import json
import time

import pytest

from backend.agent import runtime as runtime_mod
from backend.agent.runtime import (
    DoneEvent,
    ErrorEvent,
    LangGraphAgentRuntime,
    TokenEvent,
    ToolCallEvent,
    ToolErrorEvent,
    ToolResultEvent,
    ToolRuntimeContext,
    TokensUsedEvent,
    _event_from_custom_payload,
    _history_to_anthropic_messages,
)


@pytest.fixture
def fake_creds_file(tmp_path, monkeypatch):
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps({
        "claudeAiOauth": {
            "accessToken": "live-access",
            "refreshToken": "live-refresh",
            "expiresAt": int((time.time() + 3600) * 1000),
            "scopes": ["user:inference"],
            "subscriptionType": "max",
        },
        "organizationUuid": "org-1",
    }), encoding="utf-8")
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(path))
    return path


def test_tool_runtime_context_discloses_registry_without_enabling_tools():
    context = ToolRuntimeContext.from_runtime(
        tools=[],
        deps={"tool_registry": [
            {"name": "create_job", "description": "Kick off a clipping job."},
            {"name": "list_jobs", "description": "List recent jobs."},
            {"name": "list_jobs", "description": "Duplicate ignored."},
        ]},
    )

    block = context.system_block()
    assert context.execution_enabled is False
    assert "Tool execution is disabled" in block
    assert "There are 2 registered backend tools" in block
    assert "create_job: Kick off a clipping job." in block
    assert "list_jobs: List recent jobs." in block
    assert "render_clip" not in block


def test_history_to_anthropic_messages_replays_tool_record():
    history = [
        {"role": "user", "content": {"text": "list jobs"}},
        {"role": "assistant", "content": {
            "text": "Checking.",
            "tool_record": [
                {"call": {
                    "id": "tu_1",
                    "name": "list_jobs",
                    "argsJson": '{"limit": 5}',
                    "status": "running",
                }},
                {"result": {
                    "tool_call_id": "tu_1",
                    "result_json": '[{"id": "j1"}]',
                    "latency_ms": 42,
                }},
            ],
        }},
    ]

    out = _history_to_anthropic_messages(history)
    assert out[0] == {"role": "user", "content": "list jobs"}
    assert out[1]["role"] == "assistant"
    assert out[1]["content"][0] == {"type": "text", "text": "Checking."}
    assert out[1]["content"][1] == {
        "type": "tool_use",
        "id": "tu_1",
        "name": "list_jobs",
        "input": {"limit": 5},
    }
    assert out[2] == {
        "role": "user",
        "content": [{
            "type": "tool_result",
            "tool_use_id": "tu_1",
            "content": '[{"id": "j1"}]',
        }],
    }


def test_custom_payload_maps_to_runtime_events():
    assert _event_from_custom_payload(
        {"event": "token", "text": "hi"},
        "claude-sonnet-4-6",
    ) == TokenEvent(text="hi")
    assert isinstance(_event_from_custom_payload(
        {"event": "tool_call", "tool_call": {"id": "tu_1"}},
        "claude-sonnet-4-6",
    ), ToolCallEvent)
    assert isinstance(_event_from_custom_payload(
        {"event": "tool_result", "tool_call_id": "tu_1", "result_json": "{}"},
        "claude-sonnet-4-6",
    ), ToolResultEvent)
    assert isinstance(_event_from_custom_payload(
        {"event": "tool_error", "tool_call_id": "tu_1", "error": "boom"},
        "claude-sonnet-4-6",
    ), ToolErrorEvent)
    usage = _event_from_custom_payload(
        {"event": "tokens_used", "in": 10, "out": 20},
        "claude-sonnet-4-6",
    )
    assert isinstance(usage, TokensUsedEvent)
    assert usage.cost_usd > 0
    assert isinstance(_event_from_custom_payload(
        {"event": "error", "error": "bad"},
        "claude-sonnet-4-6",
    ), ErrorEvent)


@pytest.mark.asyncio
async def test_langgraph_runtime_streams_non_claude_provider(monkeypatch):
    captured: dict[str, str] = {}

    def fake_get_provider(name=None):
        captured["provider"] = name

        def call(prompt: str, model: str | None = None) -> str:
            captured["prompt"] = prompt
            captured["model"] = model or ""
            return "hello from deepseek"

        return call

    monkeypatch.setattr("pipeline.llm_providers.get_provider", fake_get_provider)
    runtime = LangGraphAgentRuntime()

    events = [event async for event in runtime.stream(
        user_text="hi",
        history=[],
        provider="deepseek",
        model="deepseek-chat",
        tools=[],
        deps={"tool_registry": [
            {"name": "list_jobs", "description": "List jobs."},
        ]},
    )]

    assert [type(event).__name__ for event in events] == ["TokenEvent", "DoneEvent"]
    assert events[0] == TokenEvent(text="hello from deepseek")
    assert captured["provider"] == "deepseek"
    assert captured["model"] == "deepseek-chat"
    assert "Tool execution is disabled" in captured["prompt"]
    assert "list_jobs: List jobs." in captured["prompt"]
    assert isinstance(events[-1], DoneEvent)


@pytest.mark.asyncio
async def test_langgraph_runtime_streams_plain_text_with_registry_context(
    fake_creds_file, monkeypatch,
):
    captured_bodies: list[dict] = []

    async def fake_stream_one_turn(*, base_url, headers, body):
        captured_bodies.append(body)
        yield {"type": "token", "text": "I have 2 tools."}
        yield {"type": "usage", "input_tokens": 12, "output_tokens": 5}
        yield {"type": "stop_reason", "stop_reason": "end_turn"}

    monkeypatch.setattr(runtime_mod, "_stream_one_turn", fake_stream_one_turn)

    runtime = LangGraphAgentRuntime()
    events = [event async for event in runtime.stream(
        user_text="how many tools do you have?",
        history=[],
        provider="claude_oauth",
        model="claude-sonnet-4-6",
        tools=[],
        deps={"tool_registry": [
            {"name": "create_job", "description": "Create a job."},
            {"name": "rerender_clip", "description": "Render a clip again."},
        ]},
    )]

    assert [type(event).__name__ for event in events] == [
        "TokenEvent", "TokensUsedEvent", "DoneEvent",
    ]
    body = captured_bodies[0]
    assert body["tools"] == []
    assert "Tool registry context for this turn" in body["system"][2]["text"]
    assert "Tool execution is disabled" in body["system"][2]["text"]
    assert "There are 2 registered backend tools" in body["system"][2]["text"]
    assert "rerender_clip: Render a clip again." in body["system"][2]["text"]
    assert "\n  - render_clip:" not in body["system"][2]["text"]


@pytest.mark.asyncio
async def test_langgraph_runtime_executes_tool_loop(fake_creds_file, monkeypatch):
    captured_bodies: list[dict] = []
    tool_args: list[dict] = []

    async def fake_stream_one_turn(*, base_url, headers, body):
        captured_bodies.append(body)
        if len(captured_bodies) == 1:
            assert body["tools"][0]["name"] == "echo_tool"
            yield {
                "type": "tool_call",
                "tool_call": {
                    "id": "tu_1",
                    "name": "echo_tool",
                    "argsJson": '{"value": 3}',
                    "status": "running",
                },
            }
            yield {"type": "stop_reason", "stop_reason": "tool_use"}
            return

        assert body["messages"][-1]["role"] == "user"
        assert body["messages"][-1]["content"][0]["type"] == "tool_result"
        yield {"type": "token", "text": "done"}
        yield {"type": "stop_reason", "stop_reason": "end_turn"}

    def echo_tool(args: dict) -> dict:
        tool_args.append(args)
        return {"echo": args["value"]}

    monkeypatch.setattr(runtime_mod, "_stream_one_turn", fake_stream_one_turn)

    runtime = LangGraphAgentRuntime()
    events = [event async for event in runtime.stream(
        user_text="call echo",
        history=[],
        provider="claude_oauth",
        model="claude-sonnet-4-6",
        tools=[{
            "name": "echo_tool",
            "description": "Echo a value.",
            "parameters": {
                "type": "object",
                "properties": {"value": {"type": "integer"}},
                "required": ["value"],
            },
            "fn": echo_tool,
        }],
        deps={},
    )]

    names = [type(event).__name__ for event in events]
    assert names == ["ToolCallEvent", "ToolResultEvent", "TokenEvent", "DoneEvent"]
    assert tool_args == [{"value": 3}]
    assert len(captured_bodies) == 2


@pytest.mark.asyncio
async def test_langgraph_runtime_executes_generic_provider_tool_loop(monkeypatch):
    prompts: list[str] = []
    tool_args: list[dict] = []

    def fake_get_provider(name=None):
        assert name == "deepseek"

        def call(prompt: str, model: str | None = None) -> str:
            prompts.append(prompt)
            if len(prompts) == 1:
                return json.dumps({
                    "answer": None,
                    "tool_call": {
                        "name": "echo_tool",
                        "args": {"value": 3},
                    },
                })
            assert "echo_tool result" in prompt
            return json.dumps({"answer": "done", "tool_call": None})

        return call

    def echo_tool(args: dict) -> dict:
        tool_args.append(args)
        return {"echo": args["value"]}

    monkeypatch.setattr("pipeline.llm_providers.get_provider", fake_get_provider)

    runtime = LangGraphAgentRuntime()
    events = [event async for event in runtime.stream(
        user_text="call echo",
        history=[],
        provider="deepseek",
        model="deepseek-chat",
        tools=[{
            "name": "echo_tool",
            "description": "Echo a value.",
            "parameters": {
                "type": "object",
                "properties": {"value": {"type": "integer"}},
                "required": ["value"],
            },
            "fn": echo_tool,
        }],
        deps={},
    )]

    names = [type(event).__name__ for event in events]
    assert names == [
        "ToolCallEvent", "ToolResultEvent", "TokenEvent", "DoneEvent",
    ]
    assert tool_args == [{"value": 3}]
    assert len(prompts) == 2


@pytest.mark.asyncio
async def test_langgraph_runtime_stops_duplicate_generic_tool_call(monkeypatch):
    prompts: list[str] = []
    tool_args: list[dict] = []

    def fake_get_provider(name=None):
        assert name == "deepseek"

        def call(prompt: str, model: str | None = None) -> str:
            prompts.append(prompt)
            return json.dumps({
                "answer": None,
                "tool_call": {
                    "name": "echo_tool",
                    "args": {"value": 3},
                },
            })

        return call

    def echo_tool(args: dict) -> dict:
        tool_args.append(args)
        return {"echo": args["value"]}

    monkeypatch.setattr("pipeline.llm_providers.get_provider", fake_get_provider)

    runtime = LangGraphAgentRuntime()
    events = [event async for event in runtime.stream(
        user_text="call echo",
        history=[],
        provider="deepseek",
        model="deepseek-chat",
        tools=[{
            "name": "echo_tool",
            "description": "Echo a value.",
            "parameters": {
                "type": "object",
                "properties": {"value": {"type": "integer"}},
                "required": ["value"],
            },
            "fn": echo_tool,
        }],
        deps={},
    )]

    names = [type(event).__name__ for event in events]
    assert names == [
        "ToolCallEvent", "ToolResultEvent", "TokenEvent", "DoneEvent",
    ]
    assert tool_args == [{"value": 3}]
    assert '"echo": 3' in next(e.text for e in events if isinstance(e, TokenEvent))
    assert len(prompts) == 2


@pytest.mark.asyncio
async def test_langgraph_runtime_finalizes_from_ytvid_summary_on_duplicate_tool(monkeypatch):
    prompts: list[str] = []
    tool_args: list[tuple[str, dict]] = []

    def fake_get_provider(name=None):
        assert name == "deepseek"

        def call(prompt: str, model: str | None = None) -> str:
            prompts.append(prompt)
            if len(prompts) == 1:
                return json.dumps({
                    "answer": None,
                    "tool_call": {
                        "name": "ytvid_ingest_video",
                        "args": {"video_url": "https://www.youtube.com/watch?v=CEvIs9y1uog"},
                    },
                })
            if len(prompts) == 2:
                return json.dumps({
                    "answer": None,
                    "tool_call": {
                        "name": "ytvid_get_summary",
                        "args": {"video_id": "CEvIs9y1uog"},
                    },
                })
            return json.dumps({
                "answer": None,
                "tool_call": {
                    "name": "ytvid_ingest_video",
                    "args": {"video_url": "https://www.youtube.com/watch?v=CEvIs9y1uog"},
                },
            })

        return call

    def ingest(args: dict) -> dict:
        tool_args.append(("ytvid_ingest_video", args))
        return {"videoId": "CEvIs9y1uog", "processingComplete": True}

    def summary(args: dict) -> dict:
        tool_args.append(("ytvid_get_summary", args))
        return {"status": "success", "summary": "# Video Summary\n\nKey points."}

    monkeypatch.setattr("pipeline.llm_providers.get_provider", fake_get_provider)

    runtime = LangGraphAgentRuntime()
    events = [event async for event in runtime.stream(
        user_text="summarize this video",
        history=[],
        provider="deepseek",
        model="deepseek-chat",
        tools=[
            {
                "name": "ytvid_ingest_video",
                "description": "Ingest a video.",
                "parameters": {"type": "object", "properties": {}},
                "fn": ingest,
            },
            {
                "name": "ytvid_get_summary",
                "description": "Get summary.",
                "parameters": {"type": "object", "properties": {}},
                "result_policy": "final_answer",
                "fn": summary,
            },
        ],
        deps={},
    )]

    names = [type(event).__name__ for event in events]
    assert names == [
        "ToolCallEvent",
        "ToolResultEvent",
        "ToolCallEvent",
        "ToolResultEvent",
        "TokenEvent",
        "DoneEvent",
    ]
    assert tool_args == [
        ("ytvid_ingest_video", {"video_url": "https://www.youtube.com/watch?v=CEvIs9y1uog"}),
        ("ytvid_get_summary", {"video_id": "CEvIs9y1uog"}),
    ]
    text = next(e.text for e in events if isinstance(e, TokenEvent))
    assert text == "# Video Summary\n\nKey points."
    assert "already ran" not in text


@pytest.mark.asyncio
async def test_langgraph_runtime_closes_pending_tool_on_loop_cap(monkeypatch):
    prompts: list[str] = []
    tool_args: list[dict] = []

    def fake_get_provider(name=None):
        assert name == "deepseek"

        def call(prompt: str, model: str | None = None) -> str:
            prompts.append(prompt)
            return json.dumps({
                "answer": None,
                "tool_call": {
                    "name": "echo_tool",
                    "args": {"value": len(prompts)},
                },
            })

        return call

    def echo_tool(args: dict) -> dict:
        tool_args.append(args)
        return {"echo": args["value"]}

    monkeypatch.setattr("pipeline.llm_providers.get_provider", fake_get_provider)

    runtime = LangGraphAgentRuntime()
    runtime.MAX_TOOL_LOOPS = 2
    events = [event async for event in runtime.stream(
        user_text="call echo",
        history=[],
        provider="deepseek",
        model="deepseek-chat",
        tools=[{
            "name": "echo_tool",
            "description": "Echo a value.",
            "parameters": {
                "type": "object",
                "properties": {"value": {"type": "integer"}},
                "required": ["value"],
            },
            "fn": echo_tool,
        }],
        deps={},
    )]

    names = [type(event).__name__ for event in events]
    assert names == [
        "ToolCallEvent",
        "ToolResultEvent",
        "ToolCallEvent",
        "ToolErrorEvent",
        "TokenEvent",
        "ErrorEvent",
        "DoneEvent",
    ]
    assert tool_args == [{"value": 1}]
    assert "MAX_TOOL_LOOPS=2" in next(e.error for e in events if isinstance(e, ToolErrorEvent))
    assert '"echo": 1' in next(e.text for e in events if isinstance(e, TokenEvent))


def test_runtime_factory_picks_langgraph_when_env_set(monkeypatch):
    monkeypatch.setenv("CLIPER_AGENT_RUNTIME", "langgraph")
    runtime_mod.reset_runtime()
    try:
        assert isinstance(runtime_mod.get_runtime(), LangGraphAgentRuntime)
    finally:
        runtime_mod.reset_runtime()
