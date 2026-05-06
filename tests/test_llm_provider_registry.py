"""Tests for LLM provider registry + non-Gemini providers (OpenAI / OpenRouter / Ollama)."""
import json
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest

from pipeline.highlight_detector import detect_highlights
from pipeline.llm_providers import available, get_provider, register


def _segments(end_t=200.0):
    return [
        {"start": 0.0, "end": 50.0, "text": "intro"},
        {"start": 50.0, "end": 150.0, "text": "middle"},
        {"start": 150.0, "end": end_t, "text": "outro"},
    ]


_VALID_JSON = json.dumps([
    {"start": 10.0, "end": 70.0, "title": "X", "hook": "h",
     "reason": "r", "overall_score": 80}
])


# ── Registry ──────────────────────────────────────────────────────────────────

def test_built_in_providers_registered():
    names = available()
    for expected in ("gemini", "openai", "openrouter", "ollama"):
        assert expected in names


def test_get_provider_unknown_raises():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_provider("nonexistent")


def test_register_is_idempotent():
    register("test_llm", lambda: lambda prompt, model: "[]")
    register("test_llm", lambda: lambda prompt, model: "[]")
    assert "test_llm" in available()


# ── OpenAI provider ───────────────────────────────────────────────────────────

def _fake_openai_client(content: str):
    fake_response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )
    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value = fake_response
    return fake_client


def test_openai_provider_returns_validated_highlights(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    fake_module = MagicMock()
    fake_module.OpenAI.return_value = _fake_openai_client(_VALID_JSON)
    import sys
    monkeypatch.setitem(sys.modules, "openai", fake_module)

    out = detect_highlights(
        _segments(), num_clips=1, min_dur=30, max_dur=60,
        provider="openai",
    )
    assert len(out) == 1
    assert out[0]["overall_score"] == 80


def test_openai_provider_uses_default_model(monkeypatch):
    """gpt-4o-mini should be the default unless overridden."""
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.delenv("CLIPER_LLM_MODEL", raising=False)
    captured = {}

    def fake_create(**kwargs):
        captured["model"] = kwargs["model"]
        return _fake_openai_client(_VALID_JSON).chat.completions.create()

    fake_client = MagicMock()
    fake_client.chat.completions.create.side_effect = fake_create
    fake_module = MagicMock()
    fake_module.OpenAI.return_value = fake_client
    import sys
    monkeypatch.setitem(sys.modules, "openai", fake_module)

    detect_highlights(_segments(), num_clips=1, min_dur=30, max_dur=60, provider="openai")
    assert captured["model"] == "gpt-4o-mini"


def test_openai_provider_honors_explicit_model(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    captured = {}

    def fake_create(**kwargs):
        captured["model"] = kwargs["model"]
        return _fake_openai_client(_VALID_JSON).chat.completions.create()

    fake_client = MagicMock()
    fake_client.chat.completions.create.side_effect = fake_create
    fake_module = MagicMock()
    fake_module.OpenAI.return_value = fake_client
    import sys
    monkeypatch.setitem(sys.modules, "openai", fake_module)

    detect_highlights(
        _segments(), num_clips=1, min_dur=30, max_dur=60,
        provider="openai", model="gpt-4o",
    )
    assert captured["model"] == "gpt-4o"


# ── OpenRouter provider ───────────────────────────────────────────────────────

def test_openrouter_uses_correct_base_url_and_key_env(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-or")
    captured = {}

    def fake_init(*args, **kwargs):
        captured["api_key"] = kwargs.get("api_key")
        captured["base_url"] = kwargs.get("base_url")
        instance = MagicMock()
        instance.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=_VALID_JSON))]
        )
        return instance

    fake_module = MagicMock()
    fake_module.OpenAI.side_effect = fake_init
    import sys
    monkeypatch.setitem(sys.modules, "openai", fake_module)

    detect_highlights(
        _segments(), num_clips=1, min_dur=30, max_dur=60,
        provider="openrouter",
    )
    assert captured["api_key"] == "fake-or"
    assert captured["base_url"] == "https://openrouter.ai/api/v1"


# ── Ollama provider ───────────────────────────────────────────────────────────

def test_ollama_calls_local_endpoint(monkeypatch):
    monkeypatch.setenv("CLIPER_LLM_MODEL", "llama3.1:8b")

    captured = {}

    class _FakeResp:
        def read(self_):
            return json.dumps({"response": _VALID_JSON}).encode("utf-8")
        def __enter__(self_): return self_
        def __exit__(self_, *a): return False

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["body"] = req.data
        return _FakeResp()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    out = detect_highlights(
        _segments(), num_clips=1, min_dur=30, max_dur=60,
        provider="ollama",
    )
    assert out[0]["overall_score"] == 80
    assert "/api/generate" in captured["url"]
    assert b"llama3.1:8b" in captured["body"]


def test_ollama_requires_model(monkeypatch):
    monkeypatch.delenv("CLIPER_LLM_MODEL", raising=False)
    with pytest.raises(ValueError, match="CLIPER_LLM_MODEL"):
        detect_highlights(
            _segments(), num_clips=1, min_dur=30, max_dur=60,
            provider="ollama",
        )


def test_ollama_honors_custom_host(monkeypatch):
    monkeypatch.setenv("CLIPER_LLM_MODEL", "llama3.1:8b")
    monkeypatch.setenv("CLIPER_OLLAMA_HOST", "http://insta:11434")

    captured = {}

    class _FakeResp:
        def read(self_):
            return json.dumps({"response": _VALID_JSON}).encode("utf-8")
        def __enter__(self_): return self_
        def __exit__(self_, *a): return False

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        return _FakeResp()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    detect_highlights(
        _segments(), num_clips=1, min_dur=30, max_dur=60,
        provider="ollama",
    )
    assert captured["url"].startswith("http://insta:11434")


# ── Provider switch via env var ───────────────────────────────────────────────

def test_env_var_selects_provider(monkeypatch):
    monkeypatch.setenv("CLIPER_LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    fake_module = MagicMock()
    fake_module.OpenAI.return_value = _fake_openai_client(_VALID_JSON)
    import sys
    monkeypatch.setitem(sys.modules, "openai", fake_module)

    # Don't pass provider explicitly — should pick up env
    out = detect_highlights(_segments(), num_clips=1, min_dur=30, max_dur=60)
    assert len(out) == 1
