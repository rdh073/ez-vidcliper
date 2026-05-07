"""Tests for the transcriber provider registry + factory."""
import os
from unittest.mock import patch, MagicMock
from types import SimpleNamespace

import pytest

from pipeline.transcribers import (
    available,
    get_transcriber,
    register,
    supports_word_timestamps,
)


# ── registry ──────────────────────────────────────────────────────────────────

def test_built_in_providers_registered():
    names = available()
    for expected in (
        "groq",
        "faster_whisper",
        "fwhisper_remote",
        "vexa",
        "openai_whisper",
        "openai_gpt4o",
    ):
        assert expected in names


def test_register_is_idempotent():
    def _factory():
        return lambda path: {"segments": [], "words": []}
    register("test_provider", _factory)
    register("test_provider", _factory)  # second call should not raise
    assert "test_provider" in available()


def test_get_transcriber_unknown_raises():
    with pytest.raises(ValueError, match="Unknown transcriber"):
        get_transcriber("nonexistent")


def test_get_transcriber_default_to_groq(monkeypatch):
    monkeypatch.delenv("CLIPER_TRANSCRIBER", raising=False)
    # Just verify it resolves — actual call would need GROQ_API_KEY
    fn = get_transcriber()
    assert callable(fn)


def test_get_transcriber_env_override(monkeypatch):
    monkeypatch.setenv("CLIPER_TRANSCRIBER", "openai_whisper")
    fn = get_transcriber()
    assert callable(fn)


# ── word-timestamp capability ─────────────────────────────────────────────────

def test_supports_word_timestamps_groq():
    assert supports_word_timestamps("groq") is True


def test_supports_word_timestamps_faster_whisper():
    assert supports_word_timestamps("faster_whisper") is True


def test_supports_word_timestamps_openai_whisper():
    assert supports_word_timestamps("openai_whisper") is True


def test_supports_word_timestamps_vexa():
    assert supports_word_timestamps("vexa") is True


def test_supports_word_timestamps_gpt4o_does_not():
    """gpt-4o-{mini-,}transcribe lack word timestamps per OpenAI docs."""
    assert supports_word_timestamps("openai_gpt4o") is False
    assert supports_word_timestamps("openai_gpt4o_mini") is False


# ── transcriber.transcribe(provider=...) dispatch ─────────────────────────────

def test_transcribe_with_explicit_provider(tmp_path, monkeypatch):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"\x00")
    monkeypatch.setenv("GROQ_API_KEY", "fake")

    fake_client = MagicMock()
    fake_client.audio.transcriptions.create.return_value = SimpleNamespace(
        segments=[], words=[]
    )

    from pipeline.transcriber import transcribe
    with patch("pipeline.transcribers.groq.Groq", return_value=fake_client):
        out = transcribe(str(audio), provider="groq")
    assert "segments" in out and "words" in out


# ── faster_whisper provider — error path when dep missing ─────────────────────

def test_faster_whisper_raises_helpful_import_error(tmp_path, monkeypatch):
    """If faster-whisper isn't installed, the error must say how to install it."""
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"\x00")

    # Force the import to fail by making sys.modules entry None
    import sys
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    # Also clear the cached model
    monkeypatch.setattr("pipeline.transcribers.faster_whisper_local._MODEL_CACHE", None)

    from pipeline.transcribers.faster_whisper_local import transcribe as fw_transcribe
    with pytest.raises(ImportError, match="pip install faster-whisper"):
        fw_transcribe(str(audio))


def test_openai_whisper_raises_helpful_import_error(tmp_path, monkeypatch):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"\x00")

    import sys
    monkeypatch.setitem(sys.modules, "openai", None)

    from pipeline.transcribers.openai_whisper import transcribe as ow_transcribe
    with pytest.raises(ImportError, match="pip install openai"):
        ow_transcribe(str(audio))


# ── openai_gpt4o provider returns no word timestamps ──────────────────────────

def test_openai_gpt4o_returns_empty_words(tmp_path, monkeypatch):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"\x00")
    monkeypatch.setenv("OPENAI_API_KEY", "fake")

    fake_response = SimpleNamespace(text="some transcript text")
    fake_client = MagicMock()
    fake_client.audio.transcriptions.create.return_value = fake_response

    fake_module = MagicMock()
    fake_module.OpenAI.return_value = fake_client

    import sys
    monkeypatch.setitem(sys.modules, "openai", fake_module)

    from pipeline.transcribers.openai_gpt4o import transcribe as g4_transcribe
    out = g4_transcribe(str(audio))
    assert out["words"] == []
    assert out["segments"][0]["text"] == "some transcript text"
