"""Tests for highlight detector — mocks Gemini to focus on validation/sort logic."""
import json
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from pipeline.highlight_detector import detect_highlights


def _make_segments(end_t=200.0):
    return [
        {"start": 0.0, "end": 50.0, "text": "intro"},
        {"start": 50.0, "end": 150.0, "text": "middle"},
        {"start": 150.0, "end": end_t, "text": "outro"},
    ]


def _patch_gemini(json_text: str):
    fake_response = SimpleNamespace(text=json_text)
    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = fake_response
    return patch("pipeline.highlight_detector.genai.Client", return_value=fake_client)


def test_basic_validation_and_sort(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 10.0, "end": 70.0, "title": "A", "hook": "HOOK A",
         "reason": "r", "virality_score": 60},
        {"start": 100.0, "end": 160.0, "title": "B", "hook": "HOOK B",
         "reason": "r", "virality_score": 95},
        {"start": 50.0, "end": 100.0, "title": "C", "hook": "HOOK C",
         "reason": "r", "virality_score": 75},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=3, min_dur=30, max_dur=60)

    # Sorted desc by virality_score
    assert [h["virality_score"] for h in out] == [95, 75, 60]
    assert [h["title"] for h in out] == ["B", "C", "A"]


def test_strips_markdown_fences(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = "```json\n" + json.dumps([
        {"start": 0.0, "end": 60.0, "title": "X", "hook": "h",
         "reason": "r", "virality_score": 50},
    ]) + "\n```"
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    assert len(out) == 1
    assert out[0]["title"] == "X"


def test_swapped_timestamps_are_fixed(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 80.0, "end": 20.0, "title": "swap", "hook": "h",
         "reason": "r", "virality_score": 70},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=120)
    assert out[0]["start"] < out[0]["end"]


def test_clamps_duration_to_max(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 10.0, "end": 200.0, "title": "long", "hook": "h",
         "reason": "r", "virality_score": 80},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(end_t=300.0), num_clips=1,
                                min_dur=30, max_dur=60)
    assert out[0]["end"] - out[0]["start"] <= 60.0


def test_extends_too_short_to_min_dur(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 10.0, "end": 15.0, "title": "tiny", "hook": "h",
         "reason": "r", "virality_score": 80},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    assert out[0]["end"] - out[0]["start"] >= 30.0


def test_default_score_when_missing(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 0.0, "end": 60.0, "title": "no-score", "hook": "h", "reason": "r"},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    assert out[0]["virality_score"] == 50


def test_score_clamped_to_0_100(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 0.0, "end": 60.0, "title": "over", "hook": "h",
         "reason": "r", "virality_score": 250},
        {"start": 0.0, "end": 60.0, "title": "under", "hook": "h",
         "reason": "r", "virality_score": -5},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=2, min_dur=30, max_dur=60)
    scores = sorted(h["virality_score"] for h in out)
    assert scores == [0, 100]


def test_garbage_score_falls_back_to_50(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 0.0, "end": 60.0, "title": "junk", "hook": "h",
         "reason": "r", "virality_score": "NaN-ish"},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    assert out[0]["virality_score"] == 50


def test_hook_falls_back_to_title(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 0.0, "end": 60.0, "title": "Mind-Blown", "reason": "r",
         "virality_score": 70},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    # No hook field — should fallback to title (per implementation default)
    assert out[0]["hook"] == "Mind-Blown"


def test_clamps_to_video_end(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 190.0, "end": 250.0, "title": "tail", "hook": "h",
         "reason": "r", "virality_score": 60},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(end_t=200.0), num_clips=1,
                                min_dur=10, max_dur=60)
    # video_end = 200; start clamps to 200, end can extend by min_dur
    assert out[0]["start"] <= 200.0
