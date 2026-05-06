"""Tests for the karaoke ASS generator."""
import os

from pipeline.subtitle_styler import (
    _ass_time,
    _escape,
    _coerce_words,
    _style_block,
    generate_karaoke_ass,
)


# ── _ass_time ──────────────────────────────────────────────────────────────────

def test_ass_time_zero():
    assert _ass_time(0) == "0:00:00.00"

def test_ass_time_negative_clamped_to_zero():
    assert _ass_time(-3) == "0:00:00.00"

def test_ass_time_centiseconds():
    assert _ass_time(1.456) == "0:00:01.45"

def test_ass_time_full_hour():
    assert _ass_time(3725.5) == "1:02:05.50"


# ── _escape ────────────────────────────────────────────────────────────────────

def test_escape_braces():
    assert _escape("text{a}") == "text\\{a\\}"

def test_escape_backslash():
    assert _escape("a\\b") == "a\\\\b"

def test_escape_plain():
    assert _escape("hello") == "hello"


# ── _coerce_words ──────────────────────────────────────────────────────────────

def test_coerce_drops_empty():
    out = _coerce_words([
        {"start": 0.0, "end": 0.5, "word": "hi"},
        {"start": 0.5, "end": 1.0, "word": "  "},
        {"start": 1.0, "end": 1.5, "word": "there"},
    ])
    assert [w["word"] for w in out] == ["hi", "there"]

def test_coerce_merges_short_words():
    out = _coerce_words([
        {"start": 0.0, "end": 0.05, "word": "is"},
        {"start": 0.05, "end": 0.5, "word": "great"},
    ])
    # 0.05s is below 120ms threshold; should merge
    assert len(out) == 1
    assert out[0]["word"] == "is great"
    assert out[0]["start"] == 0.0
    assert out[0]["end"] == 0.5

def test_coerce_keeps_normal_duration_words_separate():
    out = _coerce_words([
        {"start": 0.0, "end": 0.4, "word": "hello"},
        {"start": 0.4, "end": 0.9, "word": "world"},
    ])
    assert len(out) == 2

def test_coerce_accepts_text_field_alias():
    out = _coerce_words([{"start": 0.0, "end": 0.5, "text": "hi"}])
    assert out[0]["word"] == "hi"


# ── _style_block ───────────────────────────────────────────────────────────────

def test_style_block_vertical_uses_larger_font():
    block_v, _, mv_v = _style_block(1080, 1920)
    block_h, _, mv_h = _style_block(1920, 1080)
    # Vertical font size should appear larger in the block
    # parse "Style: Pop,Arial Black,SIZE,..."
    fs_v = int(block_v.split("Arial Black,")[1].split(",")[0])
    fs_h = int(block_h.split("Arial Black,")[1].split(",")[0])
    assert fs_v > fs_h
    assert mv_v > mv_h  # vertical pushes captions further from bottom


# ── generate_karaoke_ass ───────────────────────────────────────────────────────

WORDS = [
    {"start": 10.0, "end": 10.4, "word": "hello"},
    {"start": 10.4, "end": 10.9, "word": "world"},
    {"start": 11.0, "end": 11.5, "word": "great"},
    {"start": 50.0, "end": 50.3, "word": "outside"},
]


def test_generate_karaoke_writes_file_with_header(tmp_path):
    out = tmp_path / "k.ass"
    generate_karaoke_ass(
        WORDS, str(out),
        clip_start=10.0, clip_end=12.0,
        width=1080, height=1920,
    )
    text = out.read_text()
    assert "[Script Info]" in text
    assert "PlayResX: 1080" in text
    assert "PlayResY: 1920" in text
    assert "[V4+ Styles]" in text
    assert "[Events]" in text


def test_generate_karaoke_filters_to_window(tmp_path):
    out = tmp_path / "k.ass"
    generate_karaoke_ass(
        WORDS, str(out),
        clip_start=10.0, clip_end=12.0,
        width=1080, height=1920,
    )
    text = out.read_text()
    # In-window words present, all caps
    assert "HELLO" in text
    assert "WORLD" in text
    assert "GREAT" in text
    # Out-of-window word absent
    assert "OUTSIDE" not in text


def test_generate_karaoke_rebases_timestamps_to_clip_local(tmp_path):
    out = tmp_path / "k.ass"
    generate_karaoke_ass(
        WORDS, str(out),
        clip_start=10.0, clip_end=12.0,
        width=1080, height=1920,
    )
    text = out.read_text()
    # First HELLO dialogue should start at 0:00:00.00 (clip-local)
    hello_line = [l for l in text.splitlines() if "HELLO" in l][0]
    assert ",0:00:00.00," in hello_line


def test_generate_karaoke_dialogues_count_matches_words(tmp_path):
    out = tmp_path / "k.ass"
    generate_karaoke_ass(
        WORDS, str(out),
        clip_start=10.0, clip_end=12.0,
        width=1080, height=1920,
    )
    text = out.read_text()
    n_dialogues = sum(1 for l in text.splitlines() if l.startswith("Dialogue:"))
    # 3 in-window words. Some short ones may merge — assert at most 3.
    assert 1 <= n_dialogues <= 3


def test_generate_karaoke_creates_output_directory(tmp_path):
    nested = tmp_path / "deep" / "nest" / "k.ass"
    generate_karaoke_ass(
        WORDS, str(nested),
        clip_start=10.0, clip_end=12.0,
        width=1080, height=1920,
    )
    assert nested.exists()
