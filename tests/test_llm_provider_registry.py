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
    for expected in (
        "gemini", "openai", "openrouter", "ollama",
        "claude_oauth", "anthropic_api",
        "deepseek", "qwen", "kimi", "xai", "minimax",
    ):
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
    # Original LLM-provided 80 + 1 length nudge (60s clip in 45-60 band).
    assert out[0]["overall_score"] == 81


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
    # Original LLM-provided 80 + 1 length nudge (60s clip in 45-60 band).
    assert out[0]["overall_score"] == 81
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


# ── OpenAI-compatible providers (Phase: extra direct providers) ──────────────

def _capture_openai_init(monkeypatch, *, env: dict[str, str]):
    """Set up env + a fake `openai` SDK that captures (api_key, base_url)."""
    for k, v in env.items():
        monkeypatch.setenv(k, v)

    captured: dict = {}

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
    return captured


@pytest.mark.parametrize("provider,env_var,base_url,default_model", [
    ("deepseek", "DEEPSEEK_API_KEY",  "https://api.deepseek.com/v1",                                  "deepseek-chat"),
    ("qwen",     "DASHSCOPE_API_KEY", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",       "qwen-plus"),
    ("kimi",     "MOONSHOT_API_KEY",  "https://api.moonshot.ai/v1",                                   "kimi-k2-0905-preview"),
    ("xai",      "XAI_API_KEY",       "https://api.x.ai/v1",                                          "grok-3-mini"),
    ("minimax",  "MINIMAX_API_KEY",   "https://api.minimaxi.chat/v1",                                 "MiniMax-M2"),
])
def test_direct_provider_uses_correct_base_url_and_key(
    provider, env_var, base_url, default_model, monkeypatch,
):
    monkeypatch.delenv("CLIPER_LLM_MODEL", raising=False)
    captured = _capture_openai_init(monkeypatch, env={env_var: f"key-for-{provider}"})

    detect_highlights(
        _segments(), num_clips=1, min_dur=30, max_dur=60,
        provider=provider,
    )
    assert captured["api_key"] == f"key-for-{provider}"
    assert captured["base_url"] == base_url


def test_qwen_accepts_qwen_api_key_alias(monkeypatch):
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    captured = _capture_openai_init(monkeypatch, env={"QWEN_API_KEY": "qkey"})
    detect_highlights(_segments(), num_clips=1, min_dur=30, max_dur=60, provider="qwen")
    assert captured["api_key"] == "qkey"


def test_kimi_accepts_kimi_api_key_alias(monkeypatch):
    monkeypatch.delenv("MOONSHOT_API_KEY", raising=False)
    captured = _capture_openai_init(monkeypatch, env={"KIMI_API_KEY": "kkey"})
    detect_highlights(_segments(), num_clips=1, min_dur=30, max_dur=60, provider="kimi")
    assert captured["api_key"] == "kkey"


def test_minimax_honors_base_url_override(monkeypatch):
    captured = _capture_openai_init(monkeypatch, env={
        "MINIMAX_API_KEY": "mk",
        "CLIPER_MINIMAX_BASE_URL": "https://api.minimax.chat/v1",  # CN region
    })
    detect_highlights(_segments(), num_clips=1, min_dur=30, max_dur=60, provider="minimax")
    assert captured["base_url"] == "https://api.minimax.chat/v1"


# ── Anthropic direct API ─────────────────────────────────────────────────────

def test_anthropic_api_provider_uses_x_api_key_header(monkeypatch):
    """Direct Anthropic API uses x-api-key (no OAuth bearer, no betas)."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake")
    monkeypatch.delenv("CLIPER_LLM_MODEL", raising=False)

    captured: dict = {}

    class _Resp:
        status = 200
        def read(self):
            return json.dumps({"content": [{"type": "text", "text": _VALID_JSON}]}).encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_open(req, timeout=None):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = req.data
        return _Resp()

    with patch("urllib.request.urlopen", side_effect=fake_open):
        out = detect_highlights(
            _segments(), num_clips=1, min_dur=30, max_dur=60,
            provider="anthropic_api",
        )
    assert len(out) == 1

    # Hits the Messages API with the ?beta=true query suffix that
    # CLIProxyAPI uses to unlock the beta-feature surface.
    assert "/v1/messages" in captured["url"]
    assert captured["url"].endswith("?beta=true")
    headers = {k.lower(): v for k, v in captured["headers"].items()}
    assert headers["x-api-key"] == "sk-ant-fake"
    assert headers["anthropic-version"] == "2023-06-01"
    # x-api-key path: NO oauth bearer (that's only for OAuth tokens).
    assert "authorization" not in headers
    # anthropic-beta still travels with the API-key path so modern features
    # (interleaved-thinking, structured-outputs, etc.) work — minus the
    # oauth-2025-04-20 gate which only applies to OAuth bearer tokens.
    betas = headers["anthropic-beta"].split(",")
    assert "claude-code-20250219" in betas
    assert "oauth-2025-04-20" not in betas, "oauth gate must not appear on API-key path"
    assert "interleaved-thinking-2025-05-14" in betas
    # API-key-specific browser-access flag (CLIProxyAPI's useAPIKey branch).
    assert headers["anthropic-dangerous-direct-browser-access"] == "true"

    body = json.loads(captured["body"].decode("utf-8"))
    assert body["model"] == "claude-haiku-4-5"


def test_anthropic_api_raises_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from pipeline.llm_providers.anthropic_api import call
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        call("hello")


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
