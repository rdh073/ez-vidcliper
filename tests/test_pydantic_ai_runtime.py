"""Tests for PydanticAIAgentRuntime — multi-provider streaming agent.

The actual ``pydantic_ai.Agent`` is fully mocked so these tests don't make
real LLM calls. We're verifying:

  - Model-id resolution (provider mapping, passthrough, validation)
  - Tool-spec → pydantic-ai callable adapter (signature + forward)
  - Message-history conversion to ModelRequest / ModelResponse
  - Stream loop yields TokenEvent / ToolCallEvent / ToolResultEvent /
    TokensUsedEvent / DoneEvent in the right order
  - Errors during streaming surface as ErrorEvent + DoneEvent
"""
from __future__ import annotations

import inspect

import pytest

from backend.agent.runtime import (
    DoneEvent,
    ErrorEvent,
    PydanticAIAgentRuntime,
    TokenEvent,
    ToolCallEvent,
    ToolErrorEvent,
    ToolResultEvent,
    TokensUsedEvent,
    _build_pydantic_ai_model_id,
    _history_to_pydantic_ai_messages,
    _make_pydantic_tool_wrapper,
)


# ── Model-id resolution ───────────────────────────────────────────────────────

@pytest.mark.parametrize("provider,model,expected", [
    ("openai",       "gpt-4o-mini",     "openai:gpt-4o-mini"),
    ("anthropic",    "claude-haiku-4-5", "anthropic:claude-haiku-4-5"),
    ("anthropic_api","claude-haiku-4-5", "anthropic:claude-haiku-4-5"),
    ("gemini",       "gemini-2.0-flash", "google-gla:gemini-2.0-flash"),
    ("groq",         "llama3-70b-8192",  "groq:llama3-70b-8192"),
    ("xai",          "grok-3",           "xai:grok-3"),
    # Already-prefixed model passes through unchanged
    ("foo",          "vendor:m",         "vendor:m"),
    # Unknown provider falls back to bare model (pydantic-ai infers)
    ("unknown",      "gpt-4o",           "gpt-4o"),
])
def test_build_pydantic_ai_model_id(provider, model, expected):
    assert _build_pydantic_ai_model_id(provider, model) == expected


def test_build_pydantic_ai_model_id_requires_model():
    with pytest.raises(ValueError, match="explicit model"):
        _build_pydantic_ai_model_id("openai", "")


# ── Tool wrapper ──────────────────────────────────────────────────────────────

def test_tool_wrapper_signature_matches_schema():
    spec = {
        "name": "search",
        "description": "Search something.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
                "exact": {"type": "boolean"},
            },
            "required": ["query"],
        },
        "fn": lambda args: {"hits": [args["query"]]},
    }
    w = _make_pydantic_tool_wrapper(spec)
    sig = inspect.signature(w)
    params = sig.parameters
    assert "query" in params and params["query"].annotation is str
    assert "limit" in params and params["limit"].annotation is int
    assert params["limit"].default == 10
    assert "exact" in params and params["exact"].annotation is bool
    # required vs optional handled correctly
    assert params["query"].default is inspect.Parameter.empty
    assert params["exact"].default is None


def test_tool_wrapper_forwards_kwargs_as_dict_to_underlying_fn():
    received: dict = {}

    def fn(args):
        received.update(args)
        return {"ok": True, "got": args}

    spec = {
        "name": "echo",
        "description": "",
        "parameters": {
            "type": "object",
            "properties": {"x": {"type": "integer"}, "y": {"type": "string"}},
            "required": ["x"],
        },
        "fn": fn,
    }
    w = _make_pydantic_tool_wrapper(spec)
    out = w(x=3, y="hi")
    assert received == {"x": 3, "y": "hi"}
    assert out == {"ok": True, "got": {"x": 3, "y": "hi"}}


def test_tool_wrapper_skips_non_callable_fn():
    spec = {"name": "broken", "fn": "not-a-callable", "parameters": {}}
    assert _make_pydantic_tool_wrapper(spec) is None


# ── Message history conversion ────────────────────────────────────────────────

def test_history_converts_user_and_assistant_text():
    pytest.importorskip("pydantic_ai")
    from pydantic_ai.messages import ModelRequest, ModelResponse

    history = [
        {"role": "user", "content": {"text": "hi"}},
        {"role": "assistant", "content": {"text": "hello back"}},
        {"role": "tool", "content": "ignored"},  # skipped
    ]
    out = _history_to_pydantic_ai_messages(history)
    assert len(out) == 2
    assert isinstance(out[0], ModelRequest)
    assert isinstance(out[1], ModelResponse)


def test_history_skips_blank_text():
    pytest.importorskip("pydantic_ai")
    out = _history_to_pydantic_ai_messages([
        {"role": "user", "content": ""},
        {"role": "assistant", "content": {"text": "  "}},
    ])
    assert out == []


def test_history_handles_string_content():
    pytest.importorskip("pydantic_ai")
    from pydantic_ai.messages import ModelRequest

    out = _history_to_pydantic_ai_messages([
        {"role": "user", "content": "raw string"},
    ])
    assert len(out) == 1 and isinstance(out[0], ModelRequest)


# ── Stream contract — full async iteration with mocked pydantic-ai ────────────

class _FakeRunCtx:
    pass


class _FakePart:
    def __init__(self, kind: str, content: str = "", tool_name: str = "", args=None, tool_call_id: str = ""):
        self.kind = kind
        self.content = content
        self.tool_name = tool_name
        self.args = args
        self.tool_call_id = tool_call_id


class _FakePartStartEvent:
    def __init__(self, part):
        self.part = part


class _FakePartDeltaEvent:
    def __init__(self, delta):
        self.delta = delta


class _FakeTextPartDelta:
    def __init__(self, content_delta: str):
        self.content_delta = content_delta


class _FakeFunctionToolCallEvent:
    def __init__(self, tool_call_id, tool_name, args):
        self.tool_call_id = tool_call_id
        self.part = _FakePart("call", tool_name=tool_name, args=args)


class _FakeFunctionToolResultEvent:
    def __init__(self, tool_call_id, content, is_error=False):
        self.tool_call_id = tool_call_id

        class _Result:
            def __init__(self_):
                self_.content = content
                self_.is_error = is_error
        self.result = _Result()


class _AsyncCM:
    def __init__(self, items):
        self._items = items
    async def __aenter__(self):
        return self
    async def __aexit__(self, *a):
        return False
    def __aiter__(self):
        async def _gen():
            for it in self._items:
                yield it
        return _gen()


class _FakeRequestNode:
    """Pydantic-ai model-request node; ``stream(ctx)`` yields part events."""
    def __init__(self, items):
        self._items = items
    def stream(self, ctx):
        return _AsyncCM(self._items)


class _FakeCallToolsNode:
    def __init__(self, items):
        self._items = items
    def stream(self, ctx):
        return _AsyncCM(self._items)


class _FakeRun:
    def __init__(self, nodes):
        self._nodes = nodes
        self.ctx = _FakeRunCtx()
    async def __aenter__(self):
        return self
    async def __aexit__(self, *a):
        return False
    def __aiter__(self):
        async def _gen():
            for n in self._nodes:
                yield n
        return _gen()
    def usage(self):
        class _U:
            request_tokens = 12
            response_tokens = 34
        return _U()


class _FakeAgent:
    """Stand-in for pydantic_ai.Agent. Stores constructor args + driver fn."""
    last_init: dict = {}

    def __init__(self, *args, tools=None, **kwargs):
        type(self).last_init = {"args": args, "tools": tools, "kwargs": kwargs}
        # Driver function set by tests via _FakeAgent.driver = lambda: nodes
        self._driver = type(self).driver  # type: ignore[attr-defined]

    @staticmethod
    def is_model_request_node(node):
        return isinstance(node, _FakeRequestNode)

    @staticmethod
    def is_call_tools_node(node):
        return isinstance(node, _FakeCallToolsNode)

    def iter(self, user_text, message_history=None):
        type(self).last_init["user_text"] = user_text
        type(self).last_init["message_history"] = message_history
        return _FakeRun(self._driver())


@pytest.fixture
def patch_pydantic_ai(monkeypatch):
    """Wire fake pydantic-ai classes into the runtime's import path."""
    pytest.importorskip("pydantic_ai")
    import sys
    fake_mod = type(sys)("pydantic_ai")
    fake_mod.Agent = _FakeAgent
    fake_mod.Tool = lambda fn, name="", description="": {
        "name": name, "description": description, "fn": fn,
    }
    monkeypatch.setitem(sys.modules, "pydantic_ai", fake_mod)
    # Re-use the real messages module to keep _history_to_pydantic_ai_messages
    # working with real types.
    return fake_mod


def _real_msg_classes(monkeypatch):
    """Inject real pydantic-ai message types for the runtime to import."""
    import sys
    import pydantic_ai.messages as real_messages

    fake_messages = type(sys)("pydantic_ai.messages")
    fake_messages.PartDeltaEvent = _FakePartDeltaEvent
    fake_messages.PartStartEvent = _FakePartStartEvent
    fake_messages.TextPart = _FakePart
    fake_messages.TextPartDelta = _FakeTextPartDelta
    fake_messages.FunctionToolCallEvent = _FakeFunctionToolCallEvent
    fake_messages.FunctionToolResultEvent = _FakeFunctionToolResultEvent
    # Keep the real ModelRequest/etc for history conversion
    fake_messages.ModelRequest = real_messages.ModelRequest
    fake_messages.ModelResponse = real_messages.ModelResponse
    fake_messages.UserPromptPart = real_messages.UserPromptPart
    monkeypatch.setitem(sys.modules, "pydantic_ai.messages", fake_messages)


@pytest.mark.asyncio
async def test_stream_yields_token_then_done(patch_pydantic_ai, monkeypatch):
    pytest.importorskip("pytest_asyncio", reason="async test")
    _real_msg_classes(monkeypatch)

    # Drive the agent: one request node that emits two text parts, no tools.
    _FakeAgent.driver = staticmethod(lambda: [
        _FakeRequestNode([
            _FakePartStartEvent(_FakePart("text", content="Hello, ")),
            _FakePartDeltaEvent(_FakeTextPartDelta(content_delta="world")),
        ]),
    ])

    rt = PydanticAIAgentRuntime()
    events = []
    async for ev in rt.stream(
        user_text="hi",
        history=[],
        provider="openai",
        model="gpt-4o-mini",
        tools=[],
    ):
        events.append(ev)

    kinds = [type(e).__name__ for e in events]
    # Two TokenEvents → TokensUsedEvent → DoneEvent
    assert kinds == ["TokenEvent", "TokenEvent", "TokensUsedEvent", "DoneEvent"]
    assert events[0].text == "Hello, "
    assert events[1].text == "world"
    assert events[2].in_ == 12 and events[2].out == 34


@pytest.mark.asyncio
async def test_stream_emits_tool_call_and_result(patch_pydantic_ai, monkeypatch):
    _real_msg_classes(monkeypatch)

    _FakeAgent.driver = staticmethod(lambda: [
        _FakeCallToolsNode([
            _FakeFunctionToolCallEvent(
                tool_call_id="tc_1",
                tool_name="list_jobs",
                args={"limit": 5},
            ),
            _FakeFunctionToolResultEvent(
                tool_call_id="tc_1",
                content={"jobs": []},
            ),
        ]),
    ])

    rt = PydanticAIAgentRuntime()
    events = []
    async for ev in rt.stream(
        user_text="list jobs",
        history=[],
        provider="openai",
        model="gpt-4o-mini",
        tools=[{
            "name": "list_jobs",
            "description": "List jobs.",
            "parameters": {"type": "object", "properties": {"limit": {"type": "integer"}}, "required": []},
            "fn": lambda args: {"jobs": []},
        }],
    ):
        events.append(ev)

    # Should see ToolCallEvent → ToolResultEvent → TokensUsed → Done
    types_seen = [type(e).__name__ for e in events]
    assert "ToolCallEvent" in types_seen
    assert "ToolResultEvent" in types_seen
    tc = next(e for e in events if isinstance(e, ToolCallEvent))
    assert tc.tool_call["name"] == "list_jobs"
    assert tc.tool_call["id"] == "tc_1"
    tr = next(e for e in events if isinstance(e, ToolResultEvent))
    assert tr.tool_call_id == "tc_1"


@pytest.mark.asyncio
async def test_stream_emits_tool_error_on_is_error_result(patch_pydantic_ai, monkeypatch):
    _real_msg_classes(monkeypatch)

    _FakeAgent.driver = staticmethod(lambda: [
        _FakeCallToolsNode([
            _FakeFunctionToolCallEvent("tc_1", "list_jobs", {}),
            _FakeFunctionToolResultEvent("tc_1", "boom", is_error=True),
        ]),
    ])

    rt = PydanticAIAgentRuntime()
    events = [e async for e in rt.stream(
        user_text="x", history=[],
        provider="openai", model="gpt-4o-mini",
        tools=[{
            "name": "list_jobs", "description": "",
            "parameters": {"type": "object", "properties": {}, "required": []},
            "fn": lambda args: {},
        }],
    )]
    assert any(isinstance(e, ToolErrorEvent) for e in events)


@pytest.mark.asyncio
async def test_stream_surfaces_error_when_iter_raises(patch_pydantic_ai, monkeypatch):
    _real_msg_classes(monkeypatch)

    def boom():
        raise RuntimeError("provider key invalid")
    _FakeAgent.driver = staticmethod(boom)

    rt = PydanticAIAgentRuntime()
    events = [e async for e in rt.stream(
        user_text="x", history=[],
        provider="openai", model="gpt-4o-mini",
        tools=[],
    )]
    kinds = [type(e).__name__ for e in events]
    assert "ErrorEvent" in kinds
    assert "DoneEvent" in kinds
    err = next(e for e in events if isinstance(e, ErrorEvent))
    assert "provider key invalid" in err.error


@pytest.mark.asyncio
async def test_stream_yields_error_when_pydantic_ai_missing(monkeypatch):
    """Importing pydantic_ai.messages can fail in stripped envs — we should
    surface that cleanly instead of crashing the SSE stream."""
    pytest.importorskip("pydantic_ai")  # construction needs the package itself
    rt = PydanticAIAgentRuntime()

    # Make the inside-stream import fail
    import sys
    monkeypatch.setitem(sys.modules, "pydantic_ai.messages", None)

    events = [e async for e in rt.stream(
        user_text="x", history=[],
        provider="openai", model="gpt-4o-mini",
        tools=[],
    )]
    kinds = [type(e).__name__ for e in events]
    assert "ErrorEvent" in kinds and "DoneEvent" in kinds


# ── Runtime selection — auto + explicit ───────────────────────────────────────

def test_runtime_factory_picks_pydantic_ai_when_env_set(monkeypatch):
    monkeypatch.setenv("CLIPER_AGENT_RUNTIME", "pydantic_ai")
    from backend.agent import runtime as runtime_mod
    runtime_mod.reset_runtime()
    rt = runtime_mod.get_runtime()
    assert isinstance(rt, PydanticAIAgentRuntime)
    runtime_mod.reset_runtime()
