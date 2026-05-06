"""Tests for the four highlight-detection upgrades:

  1. YouTube retention heatmap fetcher + boost
  2. Audio-energy peak detector + boost
  3. Hot-hook sub-scores in JSON validator
  4. Length-aware scoring nudge

All tests are pure (no live HTTP, no real ffmpeg). External calls are mocked
at the urllib / subprocess / fetch_heatmap layer.
"""
from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from pipeline.audio_energy import (
    boost_for_window as audio_boost,
    find_peak_windows,
    _parse_rms_blob,
)
from pipeline.highlight_detector import detect_highlights
from pipeline.llm_providers._validation import parse_and_validate
from pipeline.yt_heatmap import (
    boost_for_window as heatmap_boost,
    extract_video_id,
    fetch_heatmap,
)


# ── 1. YouTube heatmap fetcher ──────────────────────────────────────────────

@pytest.mark.parametrize("source,expected", [
    ("dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42", "dQw4w9WgXcQ"),
    ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/live/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("/local/path/video.mp4", None),
    ("https://vimeo.com/123456", None),
    ("", None),
    ("not-a-url", None),
])
def test_extract_video_id(source, expected):
    assert extract_video_id(source) == expected


def _fake_html_with_heatmap(markers: list[dict]) -> str:
    player_response = {
        "frameworkUpdates": {
            "entityBatchUpdate": {
                "mutations": [
                    {
                        "payload": {
                            "macroMarkersListEntity": {
                                "markersList": {
                                    "markerType": "MARKER_TYPE_HEATMAP",
                                    "markers": markers,
                                }
                            }
                        }
                    }
                ]
            }
        }
    }
    blob = json.dumps(player_response)
    return f"<html><script>var ytInitialPlayerResponse = {blob};</script></html>"


def test_fetch_heatmap_parses_markers(monkeypatch):
    markers = [
        {"startMillis": 0,     "durationMillis": 5000, "intensityScoreNormalized": 0.1},
        {"startMillis": 60000, "durationMillis": 5000, "intensityScoreNormalized": 0.95},
        {"startMillis": 120000,"durationMillis": 5000, "intensityScoreNormalized": 0.5},
    ]
    html = _fake_html_with_heatmap(markers)

    class _Resp:
        status = 200
        def read(self): return html.encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    with patch("urllib.request.urlopen", return_value=_Resp()):
        out = fetch_heatmap("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    assert len(out) == 3
    assert out[1] == (60.0, 65.0, 0.95)


def test_fetch_heatmap_returns_empty_for_non_youtube():
    # Should NOT hit the network.
    with patch("urllib.request.urlopen", side_effect=AssertionError("must not call")):
        assert fetch_heatmap("/local/file.mp4") == []
        assert fetch_heatmap("https://vimeo.com/x") == []


def test_fetch_heatmap_returns_empty_on_http_failure():
    def boom(*a, **kw):
        raise RuntimeError("network down")
    with patch("urllib.request.urlopen", side_effect=boom):
        assert fetch_heatmap("dQw4w9WgXcQ") == []


def test_fetch_heatmap_returns_empty_when_no_marker_entity(monkeypatch):
    """Some videos (low view count) just don't have heatmap data."""
    html = "<html><script>var ytInitialPlayerResponse = {};</script></html>"

    class _Resp:
        status = 200
        def read(self): return html.encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    with patch("urllib.request.urlopen", return_value=_Resp()):
        assert fetch_heatmap("dQw4w9WgXcQ") == []


def test_heatmap_boost_only_applies_to_top_percentile():
    # 10 markers ranked 0.0 to 0.9. top_pct=0.20 → only 0.8 + 0.9 qualify.
    heatmap = [(i * 10.0, i * 10.0 + 5.0, i / 10.0) for i in range(10)]

    # Window over the loudest marker (i=9, intensity=0.9, 90-95s)
    boost = heatmap_boost(89, 96, heatmap, top_pct=0.20, max_boost=5.0)
    assert boost == pytest.approx(5.0 * 0.9)

    # Window over a low marker (i=2, intensity=0.2 — below cutoff)
    boost = heatmap_boost(15, 25, heatmap, top_pct=0.20, max_boost=5.0)
    assert boost == 0.0


def test_heatmap_boost_zero_for_empty_input():
    assert heatmap_boost(0, 60, [], max_boost=5.0) == 0.0


# ── 2. Audio-energy peak detector ───────────────────────────────────────────

def test_parse_rms_blob_extracts_pts_and_db():
    blob = """
    [Parsed_ametadata_2 @ 0xabc] frame:0    pts:0    pts_time:0       lavfi.astats.Overall.RMS_level=-30.5
    [Parsed_ametadata_2 @ 0xabc] frame:1    pts:48000 pts_time:1.0    lavfi.astats.Overall.RMS_level=-22.1
    [Parsed_ametadata_2 @ 0xabc] frame:2    pts:96000 pts_time:2.0    lavfi.astats.Overall.RMS_level=-18.3
    """
    out = list(_parse_rms_blob(blob))
    assert out == [(0.0, -30.5), (1.0, -22.1), (2.0, -18.3)]


def test_find_peak_windows_returns_top_pct_only(monkeypatch):
    """Mock _sample_rms_levels so we don't actually run ffmpeg."""
    samples = [
        (0.0, -40.0),
        (1.0, -38.0),
        (2.0, -10.0),  # peak
        (3.0, -39.0),
        (4.0, -8.0),   # peak
        (5.0, -41.0),
    ]
    with patch("pipeline.audio_energy._sample_rms_levels", return_value=samples):
        out = find_peak_windows("/fake.mp3", sample_hz=1.0, top_pct=0.40, min_gap_s=0.5)

    # top 40% of 6 = 2 frames (indices 4 and 2). Both should appear as peaks.
    assert len(out) == 2
    starts = sorted(p[0] for p in out)
    assert starts == [2.0, 4.0]


def test_audio_boost_zero_when_no_overlap():
    peaks = [(0.0, 5.0, -10.0), (50.0, 55.0, -8.0)]
    assert audio_boost(20, 40, peaks) == 0.0


def test_audio_boost_full_when_loudest_peak_overlaps():
    peaks = [
        (0.0, 5.0, -30.0),
        (10.0, 15.0, -20.0),
        (20.0, 25.0, -10.0),  # loudest
    ]
    boost = audio_boost(18, 30, peaks, max_boost=3.0)
    # The loudest peak overlaps, rank 3/3 → full boost
    assert boost == pytest.approx(3.0)


def test_audio_boost_partial_for_quieter_overlap():
    peaks = [
        (0.0, 5.0, -30.0),    # rank 1/3
        (10.0, 15.0, -20.0),  # rank 2/3
        (20.0, 25.0, -10.0),  # rank 3/3
    ]
    # Only the rank-1 (quietest) peak overlaps
    boost = audio_boost(0, 6, peaks, max_boost=3.0)
    assert boost == pytest.approx(3.0 * 1 / 3)


def test_find_peak_windows_returns_empty_on_ffmpeg_failure():
    with patch("pipeline.audio_energy._sample_rms_levels", return_value=[]):
        assert find_peak_windows("/fake.mp3") == []


# ── 3. Hot-hook sub-scores in validator ─────────────────────────────────────

_SEGS = [
    {"start": 0.0, "end": 50.0, "text": "intro"},
    {"start": 50.0, "end": 200.0, "text": "main"},
]


def test_validator_passes_through_hot_hook_fields():
    raw = json.dumps([{
        "start": 10.0, "end": 70.0, "title": "T", "hook": "h", "reason": "r",
        "hook_score": 90, "flow_score": 80, "value_score": 70, "trend_score": 60,
        "conflict_score": 85, "surprise_score": 70, "reaction_score": 95, "payoff_score": 80,
        "context_penalty": 10,
        "overall_score": 88,
    }])
    out = parse_and_validate(raw, _SEGS, min_dur=30, max_dur=120)
    h = out[0]
    assert h["conflict_score"] == 85
    assert h["surprise_score"] == 70
    assert h["reaction_score"] == 95
    assert h["payoff_score"] == 80
    assert h["context_penalty"] == 10
    # LLM-provided overall (88) wins over the recompute path
    assert h["overall_score"] == 88


def test_validator_recomputes_overall_with_hot_hook_when_no_overall():
    raw = json.dumps([{
        "start": 0.0, "end": 60.0, "title": "T", "hook": "h", "reason": "r",
        "hook_score": 100, "flow_score": 100, "value_score": 100, "trend_score": 100,
        "conflict_score": 100, "surprise_score": 100, "reaction_score": 100,
        "payoff_score": 100, "context_penalty": 0,
        # overall_score deliberately omitted
    }])
    out = parse_and_validate(raw, _SEGS, min_dur=30, max_dur=120)
    # 0.40*100 + 0.20*100 + 0.25*100 + 0.15*100 + 0.10*100 + 0.05*100 - 0 = 115 → clamp 100
    assert out[0]["overall_score"] == 100


def test_validator_context_penalty_subtracts_from_recomputed_overall():
    raw = json.dumps([{
        "start": 0.0, "end": 60.0, "title": "T", "hook": "h", "reason": "r",
        "hook_score": 100, "flow_score": 100, "value_score": 100, "trend_score": 100,
        "context_penalty": 100,
    }])
    out = parse_and_validate(raw, _SEGS, min_dur=30, max_dur=120)
    # 100 (4-factor weighted to 100) - 0.10*100 = 90
    assert out[0]["overall_score"] == 90


def test_validator_hot_hook_default_zero_when_omitted():
    raw = json.dumps([{
        "start": 0.0, "end": 60.0, "title": "T", "hook": "h", "reason": "r",
    }])
    out = parse_and_validate(raw, _SEGS, min_dur=30, max_dur=120)
    h = out[0]
    assert h["conflict_score"] == 0
    assert h["surprise_score"] == 0
    assert h["reaction_score"] == 0
    assert h["payoff_score"] == 0
    assert h["context_penalty"] == 0


# ── 4. Length-aware nudge (via detect_highlights end-to-end) ────────────────

def _fake_provider(json_text: str):
    """Inject a fake LLM provider that returns canned JSON."""
    return patch(
        "pipeline.highlight_detector.get_provider",
        return_value=lambda prompt, model=None: json_text,
    )


def test_length_nudge_plus_3_for_30_to_45s():
    raw = json.dumps([{
        "start": 0.0, "end": 40.0, "title": "T", "hook": "h",
        "reason": "r", "virality_score": 50,
    }])
    with _fake_provider(raw):
        out = detect_highlights(_SEGS, num_clips=1, min_dur=30, max_dur=60)
    # 40s clip is in the 30-45 sweet spot → +3
    assert out[0]["virality_score"] == 53


def test_length_nudge_plus_1_for_45_to_60s():
    raw = json.dumps([{
        "start": 0.0, "end": 50.0, "title": "T", "hook": "h",
        "reason": "r", "virality_score": 50,
    }])
    with _fake_provider(raw):
        out = detect_highlights(_SEGS, num_clips=1, min_dur=30, max_dur=60)
    # 50s clip is in 45-60 band → +1
    assert out[0]["virality_score"] == 51


def test_length_nudge_plus_1_for_20_to_30s():
    raw = json.dumps([{
        "start": 0.0, "end": 25.0, "title": "T", "hook": "h",
        "reason": "r", "virality_score": 50,
    }])
    with _fake_provider(raw):
        out = detect_highlights(_SEGS, num_clips=1, min_dur=20, max_dur=60)
    assert out[0]["virality_score"] == 51


def test_length_nudge_zero_for_too_long():
    raw = json.dumps([{
        "start": 0.0, "end": 120.0, "title": "T", "hook": "h",
        "reason": "r", "virality_score": 50,
    }])
    with _fake_provider(raw):
        out = detect_highlights(_SEGS, num_clips=1, min_dur=30, max_dur=180)
    # 120s clip → no nudge
    assert out[0]["virality_score"] == 50


def test_length_nudge_caps_at_100():
    raw = json.dumps([{
        "start": 0.0, "end": 40.0, "title": "T", "hook": "h",
        "reason": "r", "virality_score": 99,
    }])
    with _fake_provider(raw):
        out = detect_highlights(_SEGS, num_clips=1, min_dur=30, max_dur=60)
    # 99 + 3 = 102, capped at 100
    assert out[0]["virality_score"] == 100


# ── End-to-end: heatmap + audio + length stack cleanly ──────────────────────

def test_all_three_boosts_compose():
    """Heatmap + audio + length combine into a single final score, sorted desc."""
    raw = json.dumps([{
        "start": 60.0, "end": 100.0, "title": "T", "hook": "h",
        "reason": "r", "virality_score": 70,
    }])

    fake_heatmap = [(60.0, 100.0, 1.0)]   # full heatmap intensity over the window
    fake_peaks = [(70.0, 80.0, -5.0)]      # one loud peak in the window

    with _fake_provider(raw), \
         patch("pipeline.yt_heatmap.fetch_heatmap", return_value=fake_heatmap), \
         patch("pipeline.audio_energy.find_peak_windows", return_value=fake_peaks):
        out = detect_highlights(
            _SEGS, num_clips=1, min_dur=30, max_dur=60,
            source="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            audio_path="/fake.mp3",
        )

    h = out[0]
    # 70 (LLM) + ~5 (heatmap, full) + ~3 (audio, full) + 3 (length 40s) = ~81
    assert h["virality_score"] >= 80
    assert "heatmap_boost" in h
    assert "audio_boost" in h
    assert h["length_nudge"] == 3
