"""Pure-logic tests for pipeline.clipper helpers (no ffmpeg invocation)."""
import re

from pipeline.clipper import (
    _build_crop_expr,
    _ff_escape,
    _even,
    _srt_time,
    sanitize_filename,
    _build_filter_graph,
)


# ── _even ──────────────────────────────────────────────────────────────────────

def test_even_keeps_even():
    assert _even(608) == 608

def test_even_drops_odd_by_one():
    assert _even(607) == 606

def test_even_zero():
    assert _even(0) == 0


# ── _ff_escape ─────────────────────────────────────────────────────────────────

def test_ff_escape_colon():
    assert _ff_escape("/tmp/foo:bar.txt") == "/tmp/foo\\:bar.txt"

def test_ff_escape_backslash_first():
    # Backslash must be escaped before other chars to avoid double-escaping
    assert _ff_escape("a\\b:c") == "a\\\\b\\:c"

def test_ff_escape_single_quote():
    assert _ff_escape("it's") == "it\\'s"

def test_ff_escape_plain_path():
    assert _ff_escape("/home/user/file.ass") == "/home/user/file.ass"


# ── _srt_time ──────────────────────────────────────────────────────────────────

def test_srt_time_zero():
    assert _srt_time(0) == "00:00:00,000"

def test_srt_time_subsecond():
    # Use a value that doesn't suffer IEEE-754 float-mod imprecision
    assert _srt_time(1.5) == "00:00:01,500"

def test_srt_time_minutes():
    assert _srt_time(125.0) == "00:02:05,000"

def test_srt_time_hours():
    assert _srt_time(3725.5) == "01:02:05,500"


# ── sanitize_filename ──────────────────────────────────────────────────────────

def test_sanitize_filename_strips_punct():
    assert sanitize_filename("Hello, World!") == "Hello_World"

def test_sanitize_filename_truncates_to_50():
    long_name = "a" * 80
    assert len(sanitize_filename(long_name)) == 50

def test_sanitize_filename_unicode_keeps_word_chars():
    # \w is unicode-aware in Python 3 and keeps non-ASCII letters
    assert sanitize_filename("Café résumé") == "Café_résumé"

def test_sanitize_filename_strips_emoji_and_slash():
    assert sanitize_filename("foo/bar 🚀") == "foobar"


# ── _build_crop_expr ───────────────────────────────────────────────────────────

def test_crop_expr_empty_samples_is_static_center():
    expr = _build_crop_expr([], in_w=1920, crop_w=608)
    # max_x = 1920 - 608 = 1312, center = 656
    assert expr == "656.00"

def test_crop_expr_single_sample_is_static_value():
    expr = _build_crop_expr([(0.5, 0.5)], in_w=1920, crop_w=608)
    # cx = 0.5 * 1920 = 960, x = 960 - 304 = 656
    assert expr == "656.00"

def test_crop_expr_clamps_to_left():
    expr = _build_crop_expr([(0.0, 0.0)], in_w=1920, crop_w=608)
    assert expr == "0.00"

def test_crop_expr_clamps_to_right():
    expr = _build_crop_expr([(0.0, 1.0)], in_w=1920, crop_w=608)
    # max_x = 1312
    assert expr == "1312.00"

def test_crop_expr_multi_sample_quoted_and_piecewise():
    samples = [(0.0, 0.3), (1.0, 0.5), (2.0, 0.7)]
    expr = _build_crop_expr(samples, in_w=1920, crop_w=608)
    # Wrapped in single quotes
    assert expr.startswith("'") and expr.endswith("'")
    inner = expr.strip("'")
    # Has "lt(t,0.000)" before-first guard
    assert "lt(t\\,0.000)" in inner
    # Has "gte(t,2.000)" after-last guard
    assert "gte(t\\,2.000)" in inner
    # Has at least 2 piecewise segments
    segments = re.findall(r"gte\(t\\,\d", inner)
    assert len(segments) >= 2

def test_crop_expr_decimates_when_over_30_samples():
    # 100 samples → must decimate
    samples = [(float(i) * 0.1, 0.5) for i in range(100)]
    expr = _build_crop_expr(samples, in_w=1920, crop_w=608)
    # Count piecewise segments: each `(gte(...)*lt(...))*` group is one
    inner = expr.strip("'")
    segments = re.findall(r"gte\(t\\,[\d.]+\)\*lt\(t\\,[\d.]+\)", inner)
    assert len(segments) <= 30


# ── _build_filter_graph ────────────────────────────────────────────────────────

def test_filter_graph_face_mode_emits_crop_and_scale():
    fc, vert = _build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5), (1.0, 0.6)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None, hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert vert is True
    assert "crop=" in fc
    assert "scale=1080:1920" in fc
    assert "[vout]" in fc

def test_filter_graph_blur_mode_uses_split_overlay():
    fc, vert = _build_filter_graph(
        reframe="blur",
        face_centers=None,
        in_w=1920, in_h=1080,
        karaoke_ass_path=None, hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert vert is True
    assert "split" in fc
    assert "boxblur" in fc
    assert "overlay=" in fc
    assert "[vout]" in fc

def test_filter_graph_center_mode_simple_crop():
    fc, vert = _build_filter_graph(
        reframe="center",
        face_centers=None,
        in_w=1920, in_h=1080,
        karaoke_ass_path=None, hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert vert is True
    assert "crop=" in fc and "(iw-" in fc

def test_filter_graph_none_mode_horizontal_passthrough():
    fc, vert = _build_filter_graph(
        reframe="none",
        face_centers=None,
        in_w=1920, in_h=1080,
        karaoke_ass_path=None, hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert vert is False
    assert "crop=" not in fc
    assert "[0:v]null[vbase]" in fc
    assert "[vout]" in fc

def test_filter_graph_with_karaoke_appends_ass_filter(tmp_path):
    ass = tmp_path / "fake.ass"
    ass.write_text("[Script Info]\n")
    fc, _ = _build_filter_graph(
        reframe="center",
        face_centers=None,
        in_w=1920, in_h=1080,
        karaoke_ass_path=str(ass),
        hook_text=None,
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    assert "ass=" in fc

def test_filter_graph_hook_uses_template_font_size_and_alpha(tmp_path):
    fc, _ = _build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text="WATCH THIS",
        template={"hook_font_size_pct": 0.10, "hook_box_alpha": 0.9},
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    # 0.10 * 1920 = 192 (vertical target_h)
    assert "fontsize=192" in fc
    # box alpha at 2dp
    assert "boxcolor=black@0.90" in fc


def test_filter_graph_hook_falls_back_to_defaults_without_template(tmp_path):
    fc, _ = _build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text="WATCH THIS",
        template=None,
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    # default 0.055 * 1920 = 105.6 → 106
    assert "fontsize=106" in fc
    assert "boxcolor=black@0.55" in fc


def test_filter_graph_terminates_on_vout():
    """Every branch must produce a [vout] sink so -map [vout] resolves."""
    for mode in ("face", "blur", "center", "none"):
        fc, _ = _build_filter_graph(
            reframe=mode,
            face_centers=[(0.0, 0.5)] if mode == "face" else None,
            in_w=1920, in_h=1080,
            karaoke_ass_path=None, hook_text=None,
            output_path="/tmp/x.mp4", temp_dir="/tmp",
        )
        assert fc.rstrip(";").endswith("[vout]"), f"mode={mode} graph missing vout: {fc}"
