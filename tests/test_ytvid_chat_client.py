"""Tests for the YTVid.Chat HTTP client used by agent tools."""
from __future__ import annotations

import httpx
import pytest

from backend.agent import ytvid_chat


def test_ytvid_ingest_video_posts_json(monkeypatch):
    monkeypatch.setenv("CLIPER_YTVID_BASE_URL", "https://ytvid.test")
    captured: dict = {}

    def fake_post(url, *, json, timeout):
        captured.update({"url": url, "json": json, "timeout": timeout})
        return httpx.Response(
            200,
            json={"videoId": "abc123", "processingComplete": True},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    out = ytvid_chat.ingest_video("https://youtu.be/abc123")

    assert out["videoId"] == "abc123"
    assert captured == {
        "url": "https://ytvid.test/api/upload",
        "json": {"videoUrl": "https://youtu.be/abc123"},
        "timeout": 60.0,
    }


def test_ytvid_summary_gets_with_video_id(monkeypatch):
    monkeypatch.setenv("CLIPER_YTVID_BASE_URL", "https://ytvid.test")
    monkeypatch.setenv("CLIPER_YTVID_TIMEOUT", "7")
    captured: dict = {}

    def fake_get(url, *, params, timeout):
        captured.update({"url": url, "params": params, "timeout": timeout})
        return httpx.Response(
            200,
            json={"status": "success", "summary": "# Summary"},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", fake_get)

    out = ytvid_chat.get_summary("abc123")

    assert out["summary"] == "# Summary"
    assert captured == {
        "url": "https://ytvid.test/api/summary",
        "params": {"videoId": "abc123"},
        "timeout": 7.0,
    }


def test_ytvid_chat_posts_required_payload(monkeypatch):
    monkeypatch.setenv("CLIPER_YTVID_BASE_URL", "https://ytvid.test")
    captured: dict = {}

    def fake_post(url, *, json, timeout):
        captured.update({"url": url, "json": json, "timeout": timeout})
        return httpx.Response(
            200,
            json={"reply": "answer"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    out = ytvid_chat.chat_with_video(
        video_id="abc123",
        user_id="cliper-agent",
        query="What is this about?",
        chat_history=[{"role": "user", "content": "previous"}],
    )

    assert out == {"reply": "answer"}
    assert captured["url"] == "https://ytvid.test/api/chat"
    assert captured["json"] == {
        "videoId": "abc123",
        "userId": "cliper-agent",
        "query": "What is this about?",
        "chatHistory": [{"role": "user", "content": "previous"}],
    }


def test_ytvid_client_surfaces_http_error(monkeypatch):
    def fake_get(url, *, params, timeout):
        return httpx.Response(
            404,
            text="not found",
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", fake_get)

    with pytest.raises(RuntimeError, match="YTVid.Chat returned HTTP 404: not found"):
        ytvid_chat.get_summary("missing")
