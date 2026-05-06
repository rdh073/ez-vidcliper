"""Phase 4 — brand-template extensions: logo / CTA overlays, aspect ratio
presets, intro/outro stitching.

These tests focus on:
  - Filter-graph string assertions (no ffmpeg invocation).
  - Schema migration + DB round-trip.
  - Pydantic validation of the new fields.
  - Intro/outro stitcher control flow under mocked ffmpeg.

Tests that would actually call ffmpeg are skipped — the renderer's body
is exercised by `test_clipper.py` already; we only validate the new
parameters here.
"""
from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from pipeline._filter_graph import (
    ASPECT_PRESETS,
    build_filter_graph,
    resolve_target_dims,
)
from pipeline._stitch import stitch_intro_outro
from pipeline.clip_renderer import RenderOptions


# ── Aspect ratio presets ──────────────────────────────────────────────────────

def test_aspect_presets_dimensions():
    assert ASPECT_PRESETS["9:16"] == (1080, 1920)
    assert ASPECT_PRESETS["1:1"] == (1080, 1080)
    assert ASPECT_PRESETS["16:9"] == (1920, 1080)


def test_resolve_target_dims_known_preset():
    assert resolve_target_dims("1:1", 1920, 1080) == (1080, 1080)


def test_resolve_target_dims_unknown_falls_back_to_source():
    assert resolve_target_dims("source", 1920, 1080) == (1920, 1080)
    assert resolve_target_dims("4:3", 640, 480) == (640, 480)


def test_filter_graph_square_aspect_emits_correct_scale():
    fc, vert = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        aspect_ratio="1:1",
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert vert is True
    assert "scale=1080:1080" in fc


def test_filter_graph_horizontal_aspect_keeps_full_width():
    fc, vert = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        aspect_ratio="16:9",
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert vert is True
    # 16:9 on a 1920x1080 source: crop_w = even(1080 * 1920 / 1080) = 1920
    assert "scale=1920:1080" in fc


# ── Logo overlay ──────────────────────────────────────────────────────────────

def _fake_logo(tmp_path: Path) -> str:
    p = tmp_path / "logo.png"
    p.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    return str(p)


def test_filter_graph_logo_uses_movie_filter(tmp_path):
    logo = _fake_logo(tmp_path)
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        template={"logo_path": logo, "logo_position": "top-right",
                  "logo_scale_pct": 0.10, "logo_opacity": 0.7},
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    assert "movie=" in fc
    assert "format=rgba" in fc
    # 0.10 * 1080 (vertical target_w) = 108
    assert "scale=108:-1" in fc
    # 0.7 opacity → colorchannelmixer aa=0.70
    assert "aa=0.70" in fc
    # top-right corner expression
    assert "overlay=W-w-" in fc


def test_filter_graph_logo_position_bottom_left(tmp_path):
    logo = _fake_logo(tmp_path)
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        template={"logo_path": logo, "logo_position": "bottom-left"},
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    # bottom-left → x=margin, y=H-h-margin
    import re
    m = re.search(r"overlay=(\d+):H-h-(\d+)", fc)
    assert m is not None, f"expected bottom-left overlay coords; got: {fc}"


def test_filter_graph_skips_logo_when_path_missing(tmp_path):
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        template={"logo_path": str(tmp_path / "nonexistent.png")},
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    assert "movie=" not in fc


# ── CTA drawtext ──────────────────────────────────────────────────────────────

def test_filter_graph_cta_drawtext_at_end_of_clip(tmp_path):
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        template={"cta_text": "FOLLOW @CLIPER", "cta_duration_s": 2.5},
        clip_duration=10.0,
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    # Without find_bold_font(), the CTA drawtext is silently skipped — but on
    # a system that has DejaVu/Liberation/etc this will succeed. Either is fine,
    # so assert conditionally.
    from pipeline._render_utils import find_bold_font
    if find_bold_font():
        assert "drawtext" in fc
        # CTA appears for the LAST 2.5s of a 10s clip → enable starts at 7.5
        assert "gte(t,7.500)" in fc
        # CTA text file written
        cta_files = list(tmp_path.glob("_cta_*.txt"))
        assert len(cta_files) == 1
        assert cta_files[0].read_text(encoding="utf-8") == "FOLLOW @CLIPER"


def test_filter_graph_no_cta_when_text_blank(tmp_path):
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        template={"cta_text": "   ", "cta_duration_s": 3.0},
        clip_duration=10.0,
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    cta_files = list(tmp_path.glob("_cta_*.txt"))
    assert len(cta_files) == 0


# ── Intro/outro stitching ─────────────────────────────────────────────────────

def test_stitch_returns_clip_unchanged_when_no_template_paths(tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"x")
    out = stitch_intro_outro(
        str(clip),
        intro_path="", outro_path="",
        target_w=1080, target_h=1920,
        temp_dir=str(tmp_path),
    )
    assert out == str(clip)


def test_stitch_returns_clip_unchanged_when_paths_dont_exist(tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"x")
    out = stitch_intro_outro(
        str(clip),
        intro_path=str(tmp_path / "nope.mp4"),
        outro_path="",
        target_w=1080, target_h=1920,
        temp_dir=str(tmp_path),
    )
    assert out == str(clip)


def test_stitch_invokes_ffmpeg_with_normalize_and_concat(tmp_path):
    clip = tmp_path / "clip.mp4"
    intro = tmp_path / "intro.mp4"
    clip.write_bytes(b"clip-bytes")
    intro.write_bytes(b"intro-bytes")

    calls: list[list[str]] = []

    def fake_run(cmd):
        calls.append(cmd)
        # Last call writes the stitched file; emulate by touching the output path.
        out_path = cmd[-1]
        # Heuristic: the output path is always the last argv after `-y ...`.
        Path(out_path).write_bytes(b"stitched")

    # Probe → say intro has audio
    def fake_probe(_path):
        return True

    with patch("pipeline._stitch.run_ffmpeg", side_effect=fake_run), \
         patch("pipeline._stitch._probe_has_audio", side_effect=fake_probe):
        out = stitch_intro_outro(
            str(clip),
            intro_path=str(intro), outro_path="",
            target_w=1080, target_h=1920,
            temp_dir=str(tmp_path),
        )
    assert out == str(clip)
    # Two ffmpeg calls: 1) normalize intro, 2) concat
    assert len(calls) == 2
    # Concat call references both inputs
    concat_cmd = " ".join(calls[1])
    assert "concat=n=2" in concat_cmd
    # Result file replaced the original clip in place
    assert clip.read_bytes() == b"stitched"


def test_stitch_failure_leaves_original_clip_untouched(tmp_path):
    clip = tmp_path / "clip.mp4"
    intro = tmp_path / "intro.mp4"
    clip.write_bytes(b"original")
    intro.write_bytes(b"i")

    def boom(_cmd):
        raise RuntimeError("ffmpeg blew up")

    with patch("pipeline._stitch.run_ffmpeg", side_effect=boom), \
         patch("pipeline._stitch._probe_has_audio", return_value=True):
        out = stitch_intro_outro(
            str(clip),
            intro_path=str(intro), outro_path="",
            target_w=1080, target_h=1920,
            temp_dir=str(tmp_path),
        )
    assert out == str(clip)
    assert clip.read_bytes() == b"original"


# ── RenderOptions plumbing ────────────────────────────────────────────────────

def test_render_options_default_aspect_is_9_16():
    opts = RenderOptions()
    assert opts.aspect_ratio == "9:16"


def test_render_options_replace_changes_aspect():
    opts = RenderOptions().replace(aspect_ratio="1:1")
    assert opts.aspect_ratio == "1:1"
    # Other defaults preserved
    assert opts.reframe == "face"


# ── DB schema migration ──────────────────────────────────────────────────────

def test_brand_template_persists_phase4_fields(tmp_path):
    from backend.job_store import JobStore

    store = JobStore(db_path=str(tmp_path / "vc.db"))
    store.init_schema()

    tpl = store.create_template(
        name="phase4-test",
        logo_path="/abs/logo.png",
        logo_position="bottom-right",
        logo_scale_pct=0.12,
        logo_opacity=0.6,
        cta_text="LIKE & FOLLOW",
        cta_duration_s=4.0,
        intro_path="/abs/intro.mp4",
        outro_path="/abs/outro.mp4",
    )
    assert tpl["logo_path"] == "/abs/logo.png"
    assert tpl["logo_position"] == "bottom-right"
    assert tpl["cta_text"] == "LIKE & FOLLOW"
    assert tpl["intro_path"] == "/abs/intro.mp4"
    assert tpl["outro_path"] == "/abs/outro.mp4"

    # Round-trip through update_template too
    updated = store.update_template(
        tpl["id"], cta_text="NEW CTA", logo_opacity=0.95,
    )
    assert updated["cta_text"] == "NEW CTA"
    assert updated["logo_opacity"] == 0.95
    # Non-touched field preserved
    assert updated["logo_path"] == "/abs/logo.png"


# ── Schema validation ────────────────────────────────────────────────────────

def test_create_job_request_accepts_aspect_ratio_choices():
    from backend.schemas import CreateJobRequest

    for ar in ("9:16", "1:1", "16:9"):
        req = CreateJobRequest(source="x.mp4", aspect_ratio=ar)
        assert req.aspect_ratio == ar


def test_create_job_request_rejects_unknown_aspect():
    from backend.schemas import CreateJobRequest

    with pytest.raises(Exception):
        CreateJobRequest(source="x.mp4", aspect_ratio="3:4")


def test_brand_template_request_accepts_phase4_fields():
    from backend.schemas import BrandTemplateRequest

    req = BrandTemplateRequest(
        name="brand",
        logo_path="/abs/l.png",
        logo_position="top-left",
        logo_scale_pct=0.05,
        logo_opacity=0.5,
        cta_text="follow",
        cta_duration_s=3.0,
        intro_path="/abs/i.mp4",
        outro_path="/abs/o.mp4",
    )
    assert req.logo_position == "top-left"
    assert req.cta_duration_s == 3.0


def test_brand_template_request_rejects_invalid_position():
    from backend.schemas import BrandTemplateRequest

    with pytest.raises(Exception):
        BrandTemplateRequest(name="brand", logo_position="middle")
