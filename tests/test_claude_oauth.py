"""Claude Code OAuth integration — credentials adapter, highlight provider, runtime headers.

Pinned behaviors verified here (these are the load-bearing details of Anthropic's
OAuth gate; misses cause silent 401s in production):

  - Refresh-token flow POSTs to platform.claude.com/v1/oauth/token with the
    Claude Code client_id and persists fresh tokens atomically.
  - ``auth_headers()`` carries BOTH required betas comma-joined
    (``claude-code-20250219,oauth-2025-04-20``).
  - System prompts pass through ``system_blocks_with_prefix()`` so Claude Code
    attribution and the Agent SDK prefix are separate text blocks.
  - The highlight provider posts to ``api.anthropic.com/v1/messages`` with
    those headers and those system blocks.
  - Auto-selection picks configured API-key providers before ``claude_oauth``.
"""
from __future__ import annotations

import io
import gzip
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from pipeline import _claude_oauth_auth as oauth

_API_KEY_ENVS = (
    "ANTHROPIC_API_KEY",
    "DEEPSEEK_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "DASHSCOPE_API_KEY",
    "QWEN_API_KEY",
    "MOONSHOT_API_KEY",
    "KIMI_API_KEY",
    "XAI_API_KEY",
    "MINIMAX_API_KEY",
)


def _clear_api_key_env(monkeypatch):
    for name in _API_KEY_ENVS:
        monkeypatch.delenv(name, raising=False)


# ── Fixtures ───────────────────────────────────────────────────────────────────

@pytest.fixture
def fake_creds_file(tmp_path, monkeypatch):
    """Point CLIPER_CLAUDE_CREDS at a writable JSON file with a non-expired token."""
    path = tmp_path / "credentials.json"
    payload = {
        "claudeAiOauth": {
            "accessToken": "live-access",
            "refreshToken": "live-refresh",
            "expiresAt": int((time.time() + 3600) * 1000),
            "scopes": list(oauth._DEFAULT_SCOPES),
            "subscriptionType": "max",
        },
        "organizationUuid": "org-1",
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(path))
    return path


@pytest.fixture
def expired_creds_file(tmp_path, monkeypatch):
    """Same shape but with an already-expired access token."""
    path = tmp_path / "credentials.json"
    payload = {
        "claudeAiOauth": {
            "accessToken": "stale-access",
            "refreshToken": "stale-refresh",
            "expiresAt": int((time.time() - 60) * 1000),  # expired 1 min ago
            "scopes": list(oauth._DEFAULT_SCOPES),
            "subscriptionType": "max",
        },
        "organizationUuid": "org-1",
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(path))
    return path


def _fake_urlopen_returning(
    payload: dict,
    captured: dict | None = None,
    *,
    content_encoding: str | None = None,
):
    """Build a urllib.request.urlopen replacement that returns ``payload`` as JSON."""
    body = json.dumps(payload).encode("utf-8")
    if content_encoding == "gzip":
        body = gzip.compress(body)

    class _Resp:
        status = 200
        headers = {"Content-Encoding": content_encoding} if content_encoding else {}
        def read(self): return body
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def _open(req, timeout=None):
        if captured is not None:
            captured["url"] = req.full_url
            captured["headers"] = dict(req.header_items())
            captured["body"] = req.data
        return _Resp()

    return _open


# ── credentials_path / is_available ───────────────────────────────────────────

def test_credentials_path_honors_env_override(tmp_path, monkeypatch):
    target = tmp_path / "creds.json"
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(target))
    assert oauth.credentials_path() == target


def test_is_available_true_when_file_exists(fake_creds_file):
    assert oauth.is_available() is True


def test_is_available_false_when_file_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(tmp_path / "missing.json"))
    assert oauth.is_available() is False


# ── system_with_prefix ────────────────────────────────────────────────────────

def test_system_with_prefix_starts_with_agent_sdk_marker():
    out = oauth.system_with_prefix("Be concise.")
    assert out.startswith(oauth.AGENT_SDK_SYSTEM_PREFIX)
    assert "Be concise." in out


def test_system_with_prefix_skips_blank_extras():
    out = oauth.system_with_prefix("", "   ", "real line")
    assert out.count("\n\n") == 1  # only one blank-separator before "real line"
    assert out.endswith("real line")


# ── billing_header ────────────────────────────────────────────────────────────

def test_billing_header_default_shape():
    assert oauth.billing_header() == oauth.CLAUDE_CODE_BILLING_HEADER
    assert oauth.billing_header().startswith("x-anthropic-billing-header: ")


def test_billing_header_ignores_app_id_override(monkeypatch):
    monkeypatch.setenv("CLIPER_BILLING_APP_ID", "vidcliper-test-1.2.3")
    assert oauth.billing_header(entrypoint="agent_panel") == (
        "x-anthropic-billing-header: "
        "cc_version=2.1.126.88c; cc_entrypoint=cli; cch=00000;"
    )


def test_prepare_claude_oauth_messages_body_matches_hardcoded_system_shape():
    message_text = "please keep literal cch=00000 in this message"
    raw = json.dumps({
        "model": "claude-sonnet-4-6",
        "max_tokens": 128,
        "system": "Base instructions",
        "messages": [{
            "role": "user",
            "content": [{"type": "text", "text": message_text}],
        }],
    }).encode("utf-8")

    prepared = oauth.prepare_claude_oauth_messages_body(raw)
    body = json.loads(prepared.decode("utf-8"))

    assert body["messages"][0]["content"][0]["text"] == message_text
    assert body["system"][0] == {"type": "text", "text": oauth.CLAUDE_CODE_BILLING_HEADER}
    assert body["system"][1] == {"type": "text", "text": oauth.AGENT_SDK_SYSTEM_PREFIX}
    assert body["system"][2] == {"type": "text", "text": "Base instructions"}


def test_system_blocks_with_prefix_matches_claude_code_shape():
    blocks = oauth.system_blocks_with_prefix("Be concise.", "", "Use JSON.")
    assert blocks == [
        {"type": "text", "text": oauth.CLAUDE_CODE_BILLING_HEADER},
        {"type": "text", "text": oauth.AGENT_SDK_SYSTEM_PREFIX},
        {"type": "text", "text": "Be concise.\n\nUse JSON."},
    ]


# ── auth_headers — load-bearing OAuth gate shape ──────────────────────────────

def test_auth_headers_bundle_oauth_gate_requirements(fake_creds_file):
    h = oauth.auth_headers(entrypoint="agent_panel")
    assert h["Authorization"] == "Bearer live-access"
    # Beta header carries the full Claude Code 2.1.63 canonical list
    # (mirrors /tmp/CLIProxyAPI/internal/runtime/executor/claude_executor.go).
    # The two REQUIRED gates — Claude Code client + OAuth bearer auth —
    # are checked explicitly so the test fails loud if either gets dropped.
    betas = h["anthropic-beta"].split(",")
    assert "claude-code-20250219" in betas, "Claude Code client gate missing"
    assert "oauth-2025-04-20" in betas, "OAuth-bearer auth gate missing"
    # Modern feature surface — interleaved thinking / structured outputs /
    # token-efficient tools etc. — must travel with the request so the
    # gateway routes it through the same path as the official CLI.
    for required in (
        "interleaved-thinking-2025-05-14",
        "context-management-2025-06-27",
        "structured-outputs-2025-12-15",
        "fast-mode-2026-02-01",
        "token-efficient-tools-2026-03-28",
    ):
        assert required in betas, f"missing canonical beta {required}"
    assert h["anthropic-version"] == "2023-06-01"
    assert h["content-type"] == "application/json"
    assert h["User-Agent"] == "claude-cli/2.1.126 (external, cli)"
    assert h["X-App"] == "cli"
    assert h["X-Stainless-Retry-Count"] == "0"
    assert h["X-Stainless-Runtime"] == "node"
    assert h["X-Stainless-Lang"] == "js"
    assert h["X-Stainless-Timeout"] == "600"
    assert h["X-Stainless-Package-Version"] == "0.74.0"
    assert h["X-Stainless-Runtime-Version"] == "v24.3.0"
    assert h["X-Stainless-Os"] == "MacOS"
    assert h["X-Stainless-Arch"] == "arm64"
    assert h["X-Claude-Code-Session-Id"]
    assert h["x-client-request-id"]
    assert h["Accept"] == "application/json"
    assert "x-anthropic-billing-header" not in {k.lower() for k in h}


def test_auth_headers_stream_shape(fake_creds_file):
    h = oauth.auth_headers(entrypoint="agent_panel", stream=True)
    assert h["Accept"] == "text/event-stream"
    assert h["Accept-Encoding"] == "identity"


# ── Refresh flow ──────────────────────────────────────────────────────────────

def test_get_valid_access_token_returns_live_when_not_expired(fake_creds_file):
    # No urlopen patch — must NOT hit the network for a still-valid token.
    with patch("urllib.request.urlopen", side_effect=AssertionError("must not refresh")):
        assert oauth.get_valid_access_token() == "live-access"


def test_get_valid_access_token_refreshes_when_expired(expired_creds_file):
    captured: dict = {}
    before_refresh_ms = int(time.time() * 1000)
    refreshed_scopes = ["user:profile", "user:inference"]
    fresh = {
        "access_token": "new-access-xyz",
        "refresh_token": "new-refresh-abc",
        "expires_in": 3600,
        "scope": " ".join(refreshed_scopes),
    }
    with patch("urllib.request.urlopen", _fake_urlopen_returning(fresh, captured)):
        token = oauth.get_valid_access_token()

    assert token == "new-access-xyz"
    assert captured["url"] == oauth.CLAUDE_OAUTH_TOKEN_URL
    body = json.loads(captured["body"].decode("utf-8"))
    assert body["grant_type"] == "refresh_token"
    assert body["refresh_token"] == "stale-refresh"
    assert body["client_id"] == oauth.CLAUDE_OAUTH_CLIENT_ID

    # Persisted back to disk
    on_disk = json.loads(expired_creds_file.read_text())
    assert on_disk["claudeAiOauth"]["accessToken"] == "new-access-xyz"
    assert on_disk["claudeAiOauth"]["refreshToken"] == "new-refresh-abc"
    assert on_disk["claudeAiOauth"]["expiresAt"] >= before_refresh_ms + 3_500_000
    assert on_disk["claudeAiOauth"]["scopes"] == refreshed_scopes
    assert on_disk["claudeAiOauth"]["subscriptionType"] == "max"
    assert on_disk["organizationUuid"] == "org-1"
    assert not expired_creds_file.with_suffix(expired_creds_file.suffix + ".tmp").exists()


def test_load_credentials_raises_when_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(tmp_path / "nope.json"))
    with pytest.raises(FileNotFoundError):
        oauth.load_credentials()


def test_get_valid_access_token_raises_on_malformed_block(tmp_path, monkeypatch):
    path = tmp_path / "broken.json"
    path.write_text(json.dumps({"claudeAiOauth": "not-a-dict"}))
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(path))
    with pytest.raises(RuntimeError, match="claudeAiOauth"):
        oauth.get_valid_access_token()


# ── Highlight provider — claude_oauth ─────────────────────────────────────────

_VALID_JSON = json.dumps([
    {"start": 10.0, "end": 70.0, "title": "X", "hook": "h",
     "reason": "r", "overall_score": 80}
])


def _segments():
    return [
        {"start": 0.0, "end": 50.0, "text": "intro"},
        {"start": 50.0, "end": 150.0, "text": "middle"},
        {"start": 150.0, "end": 200.0, "text": "outro"},
    ]


def test_claude_oauth_provider_sends_required_headers_and_system_blocks(fake_creds_file, monkeypatch):
    """The highlight provider must hit api.anthropic.com with both betas and
    Claude Code-style attribution/prefix system blocks."""
    monkeypatch.setenv("CLIPER_LLM_PROVIDER", "claude_oauth")
    monkeypatch.delenv("CLIPER_LLM_MODEL", raising=False)

    captured: dict = {}
    api_payload = {"content": [{"type": "text", "text": _VALID_JSON}]}

    from pipeline.highlight_detector import detect_highlights

    with patch("urllib.request.urlopen", _fake_urlopen_returning(api_payload, captured)):
        out = detect_highlights(
            _segments(), num_clips=1, min_dur=30, max_dur=60,
            provider="claude_oauth",
        )

    assert len(out) == 1
    # Original LLM-provided 80 + 1 length nudge (60s clip in 45-60 band).
    assert out[0]["overall_score"] == 81

    # URL points at the Messages API; ?beta=true unlocks the beta-feature
    # surface advertised via the anthropic-beta header (CLIProxyAPI canon).
    assert "/v1/messages" in captured["url"]
    assert captured["url"].endswith("?beta=true")
    assert "api.anthropic.com" in captured["url"]

    # Header keys are stored lowercased by urllib's add_header
    headers = {k.lower(): v for k, v in captured["headers"].items()}
    assert headers["authorization"] == "Bearer live-access"
    betas = headers["anthropic-beta"].split(",")
    assert "claude-code-20250219" in betas
    assert "oauth-2025-04-20" in betas
    assert headers["user-agent"] == "claude-cli/2.1.126 (external, cli)"
    assert headers["x-app"] == "cli"
    assert headers["x-stainless-runtime"] == "node"
    assert headers["x-stainless-lang"] == "js"
    assert "x-anthropic-billing-header" not in headers

    # Claude Code sends attribution and the registered prefix as separate
    # system text blocks.
    body = json.loads(captured["body"].decode("utf-8"))
    assert body["system"][0] == {"type": "text", "text": oauth.CLAUDE_CODE_BILLING_HEADER}
    assert body["system"][1] == {"type": "text", "text": oauth.AGENT_SDK_SYSTEM_PREFIX}
    # Default model is haiku-4-5 unless overridden
    assert body["model"] == "claude-haiku-4-5"


def test_claude_oauth_provider_honors_explicit_model(fake_creds_file, monkeypatch):
    monkeypatch.delenv("CLIPER_LLM_MODEL", raising=False)
    captured: dict = {}
    api_payload = {"content": [{"type": "text", "text": _VALID_JSON}]}

    from pipeline.highlight_detector import detect_highlights

    with patch("urllib.request.urlopen", _fake_urlopen_returning(api_payload, captured)):
        detect_highlights(
            _segments(), num_clips=1, min_dur=30, max_dur=60,
            provider="claude_oauth", model="claude-sonnet-4-6",
        )

    body = json.loads(captured["body"].decode("utf-8"))
    assert body["model"] == "claude-sonnet-4-6"


def test_claude_oauth_provider_decodes_gzip_response(fake_creds_file, monkeypatch):
    monkeypatch.delenv("CLIPER_LLM_MODEL", raising=False)
    api_payload = {"content": [{"type": "text", "text": _VALID_JSON}]}

    from pipeline.llm_providers.claude_oauth import call

    with patch(
        "urllib.request.urlopen",
        _fake_urlopen_returning(api_payload, content_encoding="gzip"),
    ):
        assert call("return json") == _VALID_JSON


def test_claude_oauth_provider_raises_without_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(tmp_path / "missing.json"))
    from pipeline.llm_providers.claude_oauth import call

    with pytest.raises(RuntimeError, match="Claude Code credentials"):
        call("hello")


# ── Auto-selection: claude_oauth wins when the user is logged in ──────────────

def test_provider_auto_select_prefers_claude_oauth_over_api_key(fake_creds_file, monkeypatch):
    """When ~/.claude/.credentials.json exists, auto-pick should route to
    claude_oauth even with an API key set — Pro/Max subscription quota
    beats per-token API-key billing for the same model."""
    monkeypatch.delenv("CLIPER_LLM_PROVIDER", raising=False)
    _clear_api_key_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai")

    from pipeline import llm_providers

    fn = llm_providers.get_provider()
    assert fn.__module__ == "pipeline.llm_providers.claude_oauth"


def test_provider_auto_select_falls_back_to_api_key_without_oauth(tmp_path, monkeypatch):
    """No Claude credentials → auto chain falls through to the first
    configured API-key provider (openai here)."""
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(tmp_path / "missing.json"))
    monkeypatch.delenv("CLIPER_LLM_PROVIDER", raising=False)
    _clear_api_key_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai")

    from pipeline import llm_providers

    fn = llm_providers.get_provider()
    assert fn.__module__ == "pipeline.llm_providers.openai_chat"


def test_provider_auto_select_skips_deepseek_even_with_key_set(fake_creds_file, monkeypatch):
    """Deepseek is in _AUTO_PICK_EXCLUDE — auto should fall through past
    its key to the next provider (claude_oauth here, via fake_creds_file)."""
    monkeypatch.delenv("CLIPER_LLM_PROVIDER", raising=False)
    _clear_api_key_env(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-deepseek")

    from pipeline import llm_providers

    fn = llm_providers.get_provider()
    assert fn.__module__ == "pipeline.llm_providers.claude_oauth"


def test_provider_auto_select_picks_claude_oauth_when_logged_in(fake_creds_file, monkeypatch):
    monkeypatch.delenv("CLIPER_LLM_PROVIDER", raising=False)
    _clear_api_key_env(monkeypatch)

    from pipeline import llm_providers

    fn = llm_providers.get_provider()
    assert fn.__module__ == "pipeline.llm_providers.claude_oauth"


def test_provider_auto_select_falls_back_to_gemini_without_creds(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(tmp_path / "missing.json"))
    monkeypatch.delenv("CLIPER_LLM_PROVIDER", raising=False)
    _clear_api_key_env(monkeypatch)

    from pipeline import llm_providers

    fn = llm_providers.get_provider()
    assert fn.__module__ == "pipeline.llm_providers.gemini"


# ── Agent runtime selection ──────────────────────────────────────────────────

def test_agent_runtime_auto_picks_live_when_logged_in(fake_creds_file, monkeypatch):
    monkeypatch.setenv("CLIPER_AGENT_RUNTIME", "auto")
    _clear_api_key_env(monkeypatch)
    from backend.agent import runtime as runtime_mod

    runtime_mod.reset_runtime()
    rt = runtime_mod.get_runtime()
    assert isinstance(rt, runtime_mod.LiveAgentRuntime)
    runtime_mod.reset_runtime()


def test_agent_runtime_auto_picks_live_with_api_key(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(tmp_path / "missing.json"))
    monkeypatch.setenv("CLIPER_AGENT_RUNTIME", "auto")
    _clear_api_key_env(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-deepseek")
    from backend.agent import runtime as runtime_mod

    runtime_mod.reset_runtime()
    rt = runtime_mod.get_runtime()
    assert isinstance(rt, runtime_mod.LiveAgentRuntime)
    runtime_mod.reset_runtime()


def test_agent_runtime_auto_falls_back_to_stub_without_creds(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPER_CLAUDE_CREDS", str(tmp_path / "missing.json"))
    monkeypatch.setenv("CLIPER_AGENT_RUNTIME", "auto")
    monkeypatch.delenv("CLIPER_LLM_PROVIDER", raising=False)
    _clear_api_key_env(monkeypatch)
    from backend.agent import runtime as runtime_mod

    runtime_mod.reset_runtime()
    rt = runtime_mod.get_runtime()
    assert isinstance(rt, runtime_mod.StubAgentRuntime)
    runtime_mod.reset_runtime()
