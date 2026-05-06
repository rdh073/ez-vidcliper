"""Tests for backend.routes.agent — session CRUD, message persistence, tool specs.

The SSE stream itself is hard to drive synchronously with TestClient (it
holds the connection open). We assert on the route plumbing, persistence,
and the dataclass→JSON event mapping in isolation.
"""
import json

import pytest
from fastapi.testclient import TestClient

from backend import api as api_module
from backend.agent import build_tool_specs
from backend.agent.runtime import (
    DoneEvent,
    StubAgentRuntime,
    TokenEvent,
    ToolCallEvent,
    ToolResultEvent,
    TokensUsedEvent,
    get_runtime,
    reset_runtime,
    set_runtime,
)
from backend.job_store import JobStore
from backend.routes.agent import _event_payload, _serialize_message, _serialize_session


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = JobStore(db_path=str(tmp_path / "jobs.db"))
    store.init_schema()
    monkeypatch.setattr("backend.store_singleton.store", store)
    reset_runtime()
    yield TestClient(api_module.app), store
    reset_runtime()


# ── runtime registry ───────────────────────────────────────────────────────────

def test_default_runtime_is_stub():
    reset_runtime()
    assert isinstance(get_runtime(), StubAgentRuntime)


def test_set_runtime_swaps_implementation():
    class FakeRuntime:
        async def stream(self, **kwargs):
            yield DoneEvent()
            return
    fake = FakeRuntime()
    set_runtime(fake)
    try:
        assert get_runtime() is fake
    finally:
        reset_runtime()


# ── event payload mapping ──────────────────────────────────────────────────────

def test_event_payload_token():
    assert _event_payload(TokenEvent(text="hi")) == {"type": "token", "text": "hi"}


def test_event_payload_tool_call_renames_to_camel():
    e = ToolCallEvent(tool_call={"id": "tc_1", "name": "list_jobs"})
    out = _event_payload(e)
    assert out["type"] == "tool_call"
    assert out["toolCall"] == {"id": "tc_1", "name": "list_jobs"}


def test_event_payload_tool_result_camelcases_fields():
    e = ToolResultEvent(
        tool_call_id="tc_1", result_json='{"ok": true}',
        latency_ms=42, cost_usd=0.0001,
    )
    out = _event_payload(e)
    assert out == {
        "type": "tool_result",
        "toolCallId": "tc_1",
        "resultJson": '{"ok": true}',
        "latencyMs": 42,
        "costUsd": 0.0001,
    }


def test_event_payload_tokens_used_uses_in_keyword():
    """`in` is reserved in Python so the dataclass uses `in_`. Wire format is `in`."""
    e = TokensUsedEvent(in_=10, out=20, cost_usd=0.001)
    out = _event_payload(e)
    assert out == {"type": "tokens_used", "in": 10, "out": 20, "costUsd": 0.001}


def test_event_payload_done_minimal():
    assert _event_payload(DoneEvent()) == {"type": "done"}


# ── route: create / get / list session ─────────────────────────────────────────

def test_create_session_201_with_defaults(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("CLIPER_LLM_PROVIDER", "gemini")
    r = c.post("/agent/sessions", json={})
    assert r.status_code == 201
    body = r.json()
    assert body["provider"] == "gemini"
    assert body["model"] == "gemini-2.5-flash-lite"  # provider default
    assert body["tokensIn"] == 0 and body["costUsd"] == 0.0


def test_create_session_honors_explicit_overrides(client):
    c, _ = client
    r = c.post("/agent/sessions", json={
        "provider": "openai",
        "model": "gpt-4o-mini",
        "title": "debug clip 2",
    })
    assert r.status_code == 201
    body = r.json()
    assert body["provider"] == "openai"
    assert body["model"] == "gpt-4o-mini"
    assert body["title"] == "debug clip 2"


def test_get_session_404_for_unknown(client):
    c, _ = client
    assert c.get("/agent/sessions/does-not-exist").status_code == 404


def test_get_session_returns_messages(client):
    c, store = client
    sid = c.post("/agent/sessions", json={}).json()["id"]
    store.append_agent_message(sid, role="user", content={"text": "hello"})

    r = c.get(f"/agent/sessions/{sid}")
    assert r.status_code == 200
    body = r.json()
    assert body["session"]["id"] == sid
    assert len(body["messages"]) == 1
    assert body["messages"][0]["text"] == "hello"


def test_list_sessions(client):
    c, _ = client
    c.post("/agent/sessions", json={})
    c.post("/agent/sessions", json={})
    r = c.get("/agent/sessions")
    assert r.status_code == 200
    assert len(r.json()["sessions"]) == 2


# ── route: send message ────────────────────────────────────────────────────────

def test_send_message_persists_user_turn(client):
    c, store = client
    sid = c.post("/agent/sessions", json={}).json()["id"]
    r = c.post(f"/agent/sessions/{sid}/messages", json={"text": "hi there"})
    assert r.status_code == 202
    msgs = store.get_agent_messages(sid)
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"]["text"] == "hi there"


def test_send_message_404_for_missing_session(client):
    c, _ = client
    r = c.post("/agent/sessions/missing/messages", json={"text": "hi"})
    assert r.status_code == 404


def test_send_message_rejects_blank(client):
    c, _ = client
    sid = c.post("/agent/sessions", json={}).json()["id"]
    assert c.post(f"/agent/sessions/{sid}/messages", json={"text": ""}).status_code == 422


def test_send_message_rejects_oversize(client):
    c, _ = client
    sid = c.post("/agent/sessions", json={}).json()["id"]
    huge = "a" * 9000
    assert c.post(f"/agent/sessions/{sid}/messages", json={"text": huge}).status_code == 422


# ── tool specs ─────────────────────────────────────────────────────────────────

def test_build_tool_specs_returns_expected_set(client):
    _, store = client
    specs = build_tool_specs(store)
    names = {t["name"] for t in specs}
    assert names == {
        "list_jobs", "get_job", "get_clip",
        "patch_clip", "set_clip_reaction", "rerender_clip",
    }
    for spec in specs:
        assert "description" in spec
        assert "parameters" in spec
        assert spec["parameters"]["type"] == "object"
        assert callable(spec["fn"])


def test_tool_get_clip_calls_through_to_store(client):
    _, store = client
    store.create_job("j1", "x", {})
    store.complete_job("j1", [{
        "index": 1, "title": "T", "start": 0, "end": 5, "duration": 5,
        "virality_score": 88,
    }])
    cid = store.get_clips("j1")[0]["id"]

    specs = build_tool_specs(store)
    get_clip = next(t for t in specs if t["name"] == "get_clip")
    out = get_clip["fn"]({"clip_id": cid})
    assert out["title"] == "T"
    assert out["virality_score"] == 88


def test_tool_patch_clip_validates_window(client):
    _, store = client
    store.create_job("j1", "x", {})
    store.complete_job("j1", [{
        "index": 1, "title": "T", "start": 0, "end": 5, "duration": 5,
    }])
    cid = store.get_clips("j1")[0]["id"]

    specs = build_tool_specs(store)
    patch = next(t for t in specs if t["name"] == "patch_clip")
    out = patch["fn"]({"clip_id": cid, "start": 5, "end": 3})
    assert "error" in out and "greater than" in out["error"]


def test_tool_patch_clip_recomputes_duration(client):
    _, store = client
    store.create_job("j1", "x", {})
    store.complete_job("j1", [{
        "index": 1, "title": "T", "start": 0, "end": 5, "duration": 5,
    }])
    cid = store.get_clips("j1")[0]["id"]

    specs = build_tool_specs(store)
    patch = next(t for t in specs if t["name"] == "patch_clip")
    out = patch["fn"]({"clip_id": cid, "start": 1, "end": 4})
    assert out["duration"] == 3.0


# ── serializers ────────────────────────────────────────────────────────────────

def test_serialize_session_camelcases(client):
    _, store = client
    raw = store.create_agent_session("s1", provider="gemini", model="x")
    out = _serialize_session(raw)
    assert out == {
        "id": "s1", "jobId": None, "title": "", "model": "x", "provider": "gemini",
        "tokensIn": 0, "tokensOut": 0, "costUsd": 0.0,
        "createdAt": raw["created_at"], "updatedAt": raw["updated_at"],
    }


def test_serialize_message_user(client):
    _, store = client
    store.create_agent_session("s1", provider="g", model="m")
    raw = store.append_agent_message("s1", role="user", content={"text": "hi"})
    out = _serialize_message(raw)
    assert out["role"] == "user"
    assert out["text"] == "hi"
    assert out["id"].startswith("u_")


def test_serialize_message_assistant(client):
    _, store = client
    store.create_agent_session("s1", provider="g", model="m")
    raw = store.append_agent_message("s1", role="assistant", content={"text": "yo"})
    out = _serialize_message(raw)
    assert out["role"] == "assistant"
    assert out["status"] == "done"
    assert out["toolCalls"] == []


# ── stub runtime stream ────────────────────────────────────────────────────────

def test_stub_runtime_yields_token_and_done():
    """The stub yields a tool call demo, tokens, tokens_used, done."""
    import asyncio
    runtime = StubAgentRuntime()

    async def collect():
        events = []
        async for ev in runtime.stream(
            user_text="hi",
            history=[],
            provider="gemini",
            model="x",
            tools=[{"name": "list_jobs"}],
            deps=None,
        ):
            events.append(ev)
        return events

    events = asyncio.run(collect())
    types = [getattr(e, "type", None) for e in events]
    # Demonstrates the full event taxonomy
    assert types[0] == "tool_call"
    assert types[1] == "tool_result"
    assert "token" in types
    assert types[-1] == "done"


def test_stub_runtime_skips_tool_demo_when_no_tools():
    import asyncio
    runtime = StubAgentRuntime()

    async def collect():
        return [
            ev async for ev in runtime.stream(
                user_text="hi", history=[],
                provider="gemini", model="x", tools=[], deps=None,
            )
        ]

    events = asyncio.run(collect())
    assert all(getattr(e, "type", "") not in ("tool_call", "tool_result") for e in events)
