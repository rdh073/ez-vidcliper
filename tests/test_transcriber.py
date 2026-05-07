"""Tests for transcriber — pure helpers + mocked Groq client."""
import os
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from pipeline.transcriber import _fmt_time, segments_to_text, transcribe
from pipeline.transcribers.groq import _norm


# ── _fmt_time ──────────────────────────────────────────────────────────────────

def test_fmt_time_zero():
    assert _fmt_time(0) == "00:00:00"

def test_fmt_time_minutes():
    assert _fmt_time(90.5) == "00:01:30"

def test_fmt_time_hours():
    assert _fmt_time(3725) == "01:02:05"


# ── _norm: handles dict and object responses from the SDK ─────────────────────

def test_norm_from_dict_segment():
    out = _norm({"start": 1.2, "end": 3.4, "text": "  hi  "}, text_key="text")
    assert out == {"start": 1.2, "end": 3.4, "text": "hi"}


def test_norm_from_dict_word():
    out = _norm({"start": 0.0, "end": 0.5, "word": "hello"}, text_key="word")
    assert out == {"start": 0.0, "end": 0.5, "word": "hello"}


def test_norm_from_object():
    obj = SimpleNamespace(start=1.0, end=2.0, text="world  ")
    out = _norm(obj, text_key="text")
    assert out == {"start": 1.0, "end": 2.0, "text": "world"}


# ── segments_to_text ───────────────────────────────────────────────────────────

def test_segments_to_text_format():
    segs = [
        {"start": 0.0, "end": 1.5, "text": "hello"},
        {"start": 1.5, "end": 3.0, "text": "world"},
    ]
    out = segments_to_text(segs)
    assert out == "[00:00:00 --> 00:00:01] hello\n[00:00:01 --> 00:00:03] world"


def test_segments_to_text_empty():
    assert segments_to_text([]) == ""


# ── transcribe (mocked Groq client) ────────────────────────────────────────────

def _fake_response_with_words():
    return SimpleNamespace(
        segments=[
            {"start": 0.0, "end": 2.0, "text": "Hello there"},
            SimpleNamespace(start=2.0, end=4.0, text="general kenobi"),
        ],
        words=[
            {"start": 0.0, "end": 0.5, "word": "Hello"},
            {"start": 0.5, "end": 2.0, "word": "there"},
            SimpleNamespace(start=2.0, end=2.6, word="general"),
            SimpleNamespace(start=2.6, end=4.0, word="kenobi"),
        ],
    )


def test_transcribe_returns_segments_and_words(tmp_path, monkeypatch):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"\x00\x00")
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setenv("CLIPER_TRANSCRIBER", "groq")

    fake_client = MagicMock()
    fake_client.audio.transcriptions.create.return_value = _fake_response_with_words()

    with patch("pipeline.transcribers.groq.Groq", return_value=fake_client):
        out = transcribe(str(audio))

    assert "segments" in out and "words" in out
    assert len(out["segments"]) == 2
    assert len(out["words"]) == 4
    # Heterogeneous SDK shapes (dict + object) are normalized
    assert out["segments"][0] == {"start": 0.0, "end": 2.0, "text": "Hello there"}
    assert out["segments"][1] == {"start": 2.0, "end": 4.0, "text": "general kenobi"}
    assert out["words"][2] == {"start": 2.0, "end": 2.6, "word": "general"}


def test_transcribe_passes_word_granularity(tmp_path, monkeypatch):
    """Ensure word-level timestamps are actually requested from Groq."""
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"\x00")
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setenv("CLIPER_TRANSCRIBER", "groq")

    fake_client = MagicMock()
    fake_client.audio.transcriptions.create.return_value = SimpleNamespace(
        segments=[], words=[]
    )

    with patch("pipeline.transcribers.groq.Groq", return_value=fake_client):
        transcribe(str(audio))

    call = fake_client.audio.transcriptions.create.call_args
    assert "word" in call.kwargs["timestamp_granularities"]


def test_transcribe_handles_missing_words_attr(tmp_path, monkeypatch):
    """Some responses may have only segments and no words attribute."""
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"\x00")
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setenv("CLIPER_TRANSCRIBER", "groq")

    fake_client = MagicMock()
    # SimpleNamespace without `words` attr → getattr fallback should yield []
    fake_client.audio.transcriptions.create.return_value = SimpleNamespace(
        segments=[{"start": 0.0, "end": 1.0, "text": "hi"}],
    )

    with patch("pipeline.transcribers.groq.Groq", return_value=fake_client):
        out = transcribe(str(audio))

    assert out["words"] == []
    assert len(out["segments"]) == 1
