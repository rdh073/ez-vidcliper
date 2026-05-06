"""Tests for highlight detector — mocks Gemini to focus on validation/sort logic."""
import json
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from pipeline.highlight_detector import detect_highlights
from pipeline.llm_providers._validation import build_prompt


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
    return patch("pipeline.llm_providers.gemini.genai.Client", return_value=fake_client)


def test_build_prompt_includes_canonical_video_clipper_brief():
    prompt = build_prompt(
        _make_segments(),
        num_clips=2,
        min_dur=15,
        max_dur=45,
        user_prompt="Find emotionally intense reactions",
    )

    assert "BUILT-IN CANONICAL PROMPT" in prompt
    assert "Be instruction-driven" in prompt
    assert "Do not invent visual/audio events" in prompt
    assert "Find emotionally intense reactions" in prompt
    assert "FFMPEG TIME CONTRACT" in prompt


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

    # Sorted desc by virality_score. Each clip is 60s → length nudge +1.
    assert [h["virality_score"] for h in out] == [96, 76, 61]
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
    # 50 baseline + 1 length nudge (60s clip is in 45-60s "+1" band).
    assert out[0]["virality_score"] == 51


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
    # -5 → 0 + nudge 1 = 1; 250 → 100 + nudge → capped at 100.
    assert scores == [1, 100]


def test_garbage_score_falls_back_to_50(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 0.0, "end": 60.0, "title": "junk", "hook": "h",
         "reason": "r", "virality_score": "NaN-ish"},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    # Garbage falls back to 50, then +1 length nudge (60s clip).
    assert out[0]["virality_score"] == 51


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


def test_subscores_pass_through_and_clamp(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {
            "start": 0.0, "end": 60.0, "title": "T", "hook": "H", "reason": "r",
            "hook_score": 95, "flow_score": 70, "value_score": 80, "trend_score": 65,
            "overall_score": 84,
            "caption": "🔥 hook caption", "hashtags": ["#mindset", "selfimprovement"],
            "cta": "Save this for later",
        },
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    h = out[0]
    assert h["hook_score"] == 95
    assert h["flow_score"] == 70
    assert h["value_score"] == 80
    assert h["trend_score"] == 65
    # Overall provided by LLM = 84, plus +1 length nudge (60s clip).
    assert h["overall_score"] == 85
    assert h["virality_score"] == 85  # back-compat alias mirrors overall
    assert h["caption"] == "🔥 hook caption"
    assert h["hashtags"] == ["mindset", "selfimprovement"]  # # stripped
    assert h["cta"] == "Save this for later"


def test_overall_score_recomputed_when_missing(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {
            "start": 0.0, "end": 60.0, "title": "T", "hook": "H", "reason": "r",
            "hook_score": 100, "flow_score": 100, "value_score": 100, "trend_score": 100,
            # overall_score deliberately omitted
        },
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    # weighted: 0.4*100 + 0.2*100 + 0.25*100 + 0.15*100 = 100, capped at 100
    # even with the +1 length nudge.
    assert out[0]["overall_score"] == 100


def test_subscores_default_to_50_when_omitted(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {"start": 0.0, "end": 60.0, "title": "T", "hook": "H", "reason": "r"},
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    h = out[0]
    assert h["hook_score"] == 50
    # 50 baseline + 1 length nudge (60s clip).
    assert h["overall_score"] == 51


def test_hashtags_drops_garbage_entries(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {
            "start": 0.0, "end": 60.0, "title": "T", "hook": "H", "reason": "r",
            "hashtags": ["##good", "  ", "", "okay", "#another"],
        },
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    assert out[0]["hashtags"] == ["good", "okay", "another"]


def test_hashtags_non_list_falls_back_to_empty(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    raw = json.dumps([
        {
            "start": 0.0, "end": 60.0, "title": "T", "hook": "H", "reason": "r",
            "hashtags": "mindset, selfimprovement",  # wrong type
        },
    ])
    with _patch_gemini(raw):
        out = detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60)
    assert out[0]["hashtags"] == []


def test_user_prompt_injects_into_gemini_input(monkeypatch):
    """The user_prompt parameter should reach the prompt sent to Gemini."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    captured = {}
    raw = json.dumps([
        {"start": 0.0, "end": 60.0, "title": "T", "hook": "H", "reason": "r",
         "overall_score": 70},
    ])

    from types import SimpleNamespace
    from unittest.mock import MagicMock

    def make_fake():
        fake_client = MagicMock()
        def fake_generate(*, model, contents):
            captured["contents"] = contents
            return SimpleNamespace(text=raw)
        fake_client.models.generate_content.side_effect = fake_generate
        return fake_client

    with patch("pipeline.llm_providers.gemini.genai.Client", return_value=make_fake()):
        detect_highlights(
            _make_segments(), num_clips=1, min_dur=30, max_dur=60,
            user_prompt="Focus on pricing strategy moments",
        )

    assert "pricing strategy" in captured["contents"]


def test_user_prompt_empty_string_omits_block(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    captured = {}
    raw = json.dumps([
        {"start": 0.0, "end": 60.0, "title": "T", "hook": "H", "reason": "r"},
    ])

    from types import SimpleNamespace
    from unittest.mock import MagicMock

    def make_fake():
        fake_client = MagicMock()
        def fake_generate(*, model, contents):
            captured["contents"] = contents
            return SimpleNamespace(text=raw)
        fake_client.models.generate_content.side_effect = fake_generate
        return fake_client

    with patch("pipeline.llm_providers.gemini.genai.Client", return_value=make_fake()):
        detect_highlights(_make_segments(), num_clips=1, min_dur=30, max_dur=60, user_prompt="   ")

    assert "USER NOTE" not in captured["contents"]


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
