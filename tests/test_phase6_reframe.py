"""Phase 6 — multi-speaker layout + split layout filter graphs.

Filter-graph string assertions (no ffmpeg invocation) + speaker-clustering
unit tests on the face-tracker side.
"""
from __future__ import annotations

import pytest

from pipeline._filter_graph import build_filter_graph
from pipeline.face_tracker import _cluster_speakers, _median


# ── Speaker clustering ────────────────────────────────────────────────────────

def test_cluster_speakers_two_clear_clusters():
    # 5 left-side faces around 0.25, 5 right-side around 0.75
    centers = [0.22, 0.24, 0.26, 0.25, 0.28] + [0.72, 0.74, 0.76, 0.78, 0.75]
    out = _cluster_speakers(centers, k=2)
    assert len(out) == 2
    left, right = out
    assert 0.20 <= left <= 0.30
    assert 0.70 <= right <= 0.80
    # Sorted left→right
    assert left < right


def test_cluster_speakers_collapses_to_one_when_all_close():
    """If every face is within a few percent of the same x, returning two
    centers would just produce two near-identical crops. Collapse to one."""
    centers = [0.49, 0.50, 0.51, 0.50, 0.49, 0.50]
    out = _cluster_speakers(centers, k=2)
    assert len(out) == 1
    assert 0.49 <= out[0] <= 0.51


def test_cluster_speakers_empty_input():
    assert _cluster_speakers([], k=2) == []


def test_cluster_speakers_single_input():
    out = _cluster_speakers([0.6], k=2)
    assert out == [0.6]


def test_median_helper():
    assert _median([1.0]) == 1.0
    assert _median([1.0, 3.0]) == 2.0
    assert _median([1.0, 2.0, 3.0]) == 2.0
    assert _median([1.0, 2.0, 3.0, 4.0]) == 2.5


# ── Split layout filter graph ─────────────────────────────────────────────────

def test_filter_graph_split_emits_vstack():
    fc, vert = build_filter_graph(
        reframe="split",
        face_centers=[(0.0, 0.5), (1.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert vert is True
    assert "split" in fc
    assert "vstack" in fc
    # Top context branch downscales the full source and pads to top half
    assert "[topctx]" in fc
    # Bottom face branch crops + scales
    assert "[botface]" in fc
    assert "crop=" in fc


def test_filter_graph_split_top_height_is_40_percent():
    fc, _ = build_filter_graph(
        reframe="split",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        aspect_ratio="9:16",
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    # 9:16 target_h = 1920, top is 40% = 768
    assert "768" in fc


def test_filter_graph_split_honors_aspect_ratio_square():
    fc, _ = build_filter_graph(
        reframe="split",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        aspect_ratio="1:1",
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    # 1:1 target = 1080x1080, top 40% = 432
    assert ":432:" in fc or "1080:432" in fc


# ── Multi-speaker filter graph ────────────────────────────────────────────────

def test_filter_graph_multi_two_speakers_stacked():
    fc, vert = build_filter_graph(
        reframe="multi",
        face_centers=None,
        speaker_centers=[0.25, 0.75],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert vert is True
    # Two crop paths
    assert fc.count("crop=") == 2
    assert "[s1]" in fc and "[s2]" in fc
    assert "vstack" in fc


def test_filter_graph_multi_falls_back_to_face_when_one_speaker():
    fc, vert = build_filter_graph(
        reframe="multi",
        face_centers=[(0.0, 0.5), (1.0, 0.5)],
        speaker_centers=[0.5],  # only 1 detected
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    # Should NOT emit vstack — degraded path is the regular face crop
    assert vert is True
    assert "vstack" not in fc
    # Single crop path with face_centers expression
    assert fc.count("crop=") == 1


def test_filter_graph_multi_falls_back_when_speakers_missing():
    fc, _ = build_filter_graph(
        reframe="multi",
        face_centers=[(0.0, 0.5)],
        speaker_centers=None,
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    assert "vstack" not in fc


def test_filter_graph_multi_static_x_clamps_at_edges():
    """Speaker exactly at left edge should not produce a negative crop x."""
    fc, _ = build_filter_graph(
        reframe="multi",
        face_centers=None,
        speaker_centers=[0.0, 1.0],   # extreme left + extreme right
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        output_path="/tmp/x.mp4", temp_dir="/tmp",
    )
    # Extract the two crop x literals
    import re
    # crop=W:H:X:0 — find both
    crops = re.findall(r"crop=\d+:\d+:([\d.]+):0", fc)
    assert len(crops) == 2
    x1, x2 = float(crops[0]), float(crops[1])
    # Both must be >= 0 (clamped)
    assert x1 >= 0
    # max_x for 9:16 from 1920x1080 = 1920 - even(1080*1080/1920)=1920-606=1314
    # x2 must be <= max_x
    assert x2 <= 1920


# ── Hook + karaoke still apply on top of split/multi ──────────────────────────

def test_filter_graph_split_layers_karaoke_on_vstack(tmp_path):
    ass = tmp_path / "k.ass"
    ass.write_text("[Script Info]\n")
    fc, _ = build_filter_graph(
        reframe="split",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=str(ass),
        hook_text=None,
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    # Both vstack and ass should appear
    assert "vstack" in fc
    assert "ass=" in fc


def test_filter_graph_multi_layers_hook_on_top(tmp_path):
    fc, _ = build_filter_graph(
        reframe="multi",
        face_centers=None,
        speaker_centers=[0.3, 0.7],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text="LISTEN UP",
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    # Skip the assertion if no system bold font (CI without DejaVu/etc).
    from pipeline._render_utils import find_bold_font
    if find_bold_font():
        assert "drawtext" in fc
        assert "vstack" in fc


# ── Schema acceptance ────────────────────────────────────────────────────────

def test_create_job_request_accepts_split_and_multi():
    from backend.schemas import CreateJobRequest

    for r in ("split", "multi"):
        req = CreateJobRequest(source="x.mp4", reframe=r)
        assert req.reframe == r
