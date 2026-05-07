"""Tests for /settings GET + PATCH and the apply_env_patch helper.

Covers:
  - GET shape and section grouping
  - secret redaction (preview + value:None) for *_API_KEY entries
  - non-secret values pass through plaintext
  - PATCH applies to os.environ AND .env.local
  - PATCH null clears os.environ + removes from .env.local
  - PATCH rejects unknown keys (422)
  - PATCH rejects path-class restart-required keys (422)
  - PATCH busts the agent provider catalog cache
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.settings import (
    ALLOWED_PATCH_KEYS,
    ENV_LOCAL_PATH,
    SECRET_KEYS,
    apply_env_patch,
    get_settings,
)


@pytest.fixture
def client(monkeypatch, tmp_path):
    """TestClient + an isolated .env.local in tmp_path so PATCH writes don't
    touch the real repo file. Also points Settings at empty env files so
    the test machine's real .env doesn't leak into assertions about
    unset / overwritten keys."""
    fake_env = tmp_path / ".env"
    fake_env.write_text("", encoding="utf-8")
    fake_env_local = tmp_path / ".env.local"
    monkeypatch.setattr("backend.settings.ENV_PATH", fake_env)
    monkeypatch.setattr("backend.settings.ENV_LOCAL_PATH", fake_env_local)

    # The Settings class snapshots env_file at class-definition time. Patch
    # the live model_config so subsequent get_settings() calls read the
    # tmp_path files instead of the real repo .env.
    from backend.settings import Settings
    Settings.model_config["env_file"] = (str(fake_env), str(fake_env_local))

    yield TestClient(app), fake_env_local

    # Restore real env_file paths so other test modules see the real .env.
    Settings.model_config["env_file"] = (
        str(Path(__file__).resolve().parent.parent / ".env"),
        str(Path(__file__).resolve().parent.parent / ".env.local"),
    )


def test_get_settings_returns_grouped_sections(client):
    c, _ = client
    r = c.get("/settings")
    assert r.status_code == 200
    data = r.json()
    assert set(data["sections"].keys()) >= {"providers", "transcription", "external", "advanced"}
    assert isinstance(data["allowed_patch_keys"], list)
    assert "GEMINI_API_KEY" in data["allowed_patch_keys"]


def test_secret_keys_are_redacted_in_get(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-supersecret")
    r = c.get("/settings")
    providers = {e["key"]: e for e in r.json()["sections"]["providers"]}
    entry = providers["OPENAI_API_KEY"]
    assert entry["secret"] is True
    assert entry["set"] is True
    assert entry["value"] is None  # plaintext NEVER returned for secrets
    assert entry["preview"].endswith("cret")  # last 4 of "supersecret"


def test_non_secret_values_pass_through(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("CLIPER_LLM_PROVIDER", "openai")
    r = c.get("/settings")
    providers = {e["key"]: e for e in r.json()["sections"]["providers"]}
    entry = providers["CLIPER_LLM_PROVIDER"]
    assert entry["secret"] is False
    assert entry["set"] is True
    assert entry["value"] == "openai"


def test_unset_keys_render_set_false(client, monkeypatch):
    c, _ = client
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    r = c.get("/settings")
    providers = {e["key"]: e for e in r.json()["sections"]["providers"]}
    entry = providers["XAI_API_KEY"]
    assert entry["set"] is False
    assert entry["value"] is None


def test_transcriber_options_hide_unconfigured_managed_providers(client, monkeypatch):
    c, _ = client
    monkeypatch.delenv("CLIPER_TRANSCRIBER", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    r = c.get("/settings")
    transcription = {e["key"]: e for e in r.json()["sections"]["transcription"]}
    values = [
        option["value"] if isinstance(option, dict) else option
        for option in transcription["CLIPER_TRANSCRIBER"]["options"]
    ]

    assert "groq" not in values
    assert "openai_whisper" not in values
    assert "openai_gpt4o" not in values
    assert "faster_whisper" in values
    assert "fwhisper_remote" in values


def test_transcriber_options_keep_current_provider_when_unconfigured(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("CLIPER_TRANSCRIBER", "openai_gpt4o_mini")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    r = c.get("/settings")
    transcription = {e["key"]: e for e in r.json()["sections"]["transcription"]}
    options = transcription["CLIPER_TRANSCRIBER"]["options"]
    current = next(option for option in options if option["value"] == "openai_gpt4o_mini")

    assert current["unconfigured"] == "1"


def test_patch_writes_to_os_environ(client):
    c, _ = client
    r = c.patch("/settings", json={"patch": {"OPENROUTER_API_KEY": "sk-or-test-1234"}})
    assert r.status_code == 200
    assert r.json()["applied"] == ["OPENROUTER_API_KEY"]
    assert os.environ.get("OPENROUTER_API_KEY") == "sk-or-test-1234"


def test_patch_persists_to_env_local(client):
    c, env_local = client
    c.patch("/settings", json={"patch": {"CLIPER_LLM_PROVIDER": "xai"}})
    assert env_local.exists()
    body = env_local.read_text(encoding="utf-8")
    assert "CLIPER_LLM_PROVIDER=xai" in body


def test_patch_null_clears_key(client, monkeypatch):
    c, env_local = client
    monkeypatch.setenv("OPENAI_API_KEY", "sk-old-value")
    c.patch("/settings", json={"patch": {"OPENAI_API_KEY": "sk-overwritten"}})
    assert os.environ.get("OPENAI_API_KEY") == "sk-overwritten"

    c.patch("/settings", json={"patch": {"OPENAI_API_KEY": None}})
    assert "OPENAI_API_KEY" not in os.environ
    assert "OPENAI_API_KEY" not in env_local.read_text(encoding="utf-8")


def test_patch_unknown_key_returns_422(client):
    c, _ = client
    r = c.patch("/settings", json={"patch": {"BOGUS_KEY": "x"}})
    assert r.status_code == 422
    assert "BOGUS_KEY" in r.json()["detail"]


def test_patch_disallowed_path_key_returns_422(client):
    """Storage paths and CLIPER_CLAUDE_CREDS aren't in ALLOWED_PATCH_KEYS —
    changing them mid-process would orphan handles or strand active jobs."""
    c, _ = client
    r = c.patch("/settings", json={"patch": {"CLIPER_BROLL_DIR": "/tmp/foo"}})
    assert r.status_code == 422
    assert "CLIPER_BROLL_DIR" in r.json()["detail"]


def test_patch_busts_agent_provider_catalog_cache(client, monkeypatch):
    """The provider-catalog 10-min cache must clear so credential changes
    show up in the dropdown without restart."""
    from backend.routes.agent import _model_catalog_cache

    _model_catalog_cache["test_marker"] = ("dummy", 0.0, [])
    c, _ = client
    c.patch("/settings", json={"patch": {"GEMINI_API_KEY": "fake"}})
    assert "test_marker" not in _model_catalog_cache


def test_apply_env_patch_round_trips_through_env_local(monkeypatch, tmp_path):
    """Direct test of the helper: patch → restart sim → patch survives."""
    fake = tmp_path / ".env.local"
    monkeypatch.setattr("backend.settings.ENV_LOCAL_PATH", fake)
    apply_env_patch({"GROQ_API_KEY": "gsk-t-1"})
    assert fake.read_text(encoding="utf-8").strip() == "GROQ_API_KEY=gsk-t-1"

    # Simulate a fresh process: clear os.environ, instantiate Settings.
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    # pydantic-settings reads .env in field-default order — point its
    # env_file resolver at our tmp_path .env.local explicitly.
    from backend.settings import Settings
    s = Settings(_env_file=str(fake))  # type: ignore[call-arg]
    assert s.GROQ_API_KEY == "gsk-t-1"


def test_allowed_patch_keys_is_subset_of_settings_fields():
    """Sanity: every allow-listed key must exist on the Settings class."""
    from backend.settings import Settings
    field_names = set(Settings.model_fields.keys())
    assert ALLOWED_PATCH_KEYS.issubset(field_names)
    assert SECRET_KEYS.issubset(field_names)
