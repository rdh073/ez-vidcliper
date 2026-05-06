"""Clip cutting + render orchestrator.

This module is intentionally thin — it sequences:

1. Stage A (:func:`_cut_raw`) — AV1-safe cut to a temp mp4
2. Stage B — single ``filter_complex`` render combining reframe + hook drawtext
   + ass karaoke, built by :mod:`pipeline._filter_graph`

Helpers live in:

- :mod:`pipeline._filter_graph` — pure graph construction
- :mod:`pipeline._render_utils` — ffmpeg-arg escaping, font discovery, run_ffmpeg
- :mod:`pipeline._srt`           — SRT export
"""
from __future__ import annotations

import os
from pathlib import Path

from ._filter_graph import build_filter_graph, build_crop_expr
from ._render_utils import (
    even,
    ff_escape,
    find_bold_font,
    probe_resolution,
    run_ffmpeg,
    sanitize_filename,
    write_hook_file,
)
from ._srt import export_srt, srt_time


# ── Public API ─────────────────────────────────────────────────────────────────

def cut_clip(
    video_path: str,
    start: float,
    end: float,
    output_path: str,
    *,
    reframe: str = "face",          # "face" | "blur" | "center" | "split" | "multi" | "none"
    karaoke_ass_path: str | None = None,
    hook_text: str | None = None,
    face_centers: list[tuple[float, float]] | None = None,
    speaker_centers: list[float] | None = None,
    broll_placements: list[dict] | None = None,
    template: dict | None = None,
    in_w: int | None = None,
    in_h: int | None = None,
    temp_dir: str = "temp",
    aspect_ratio: str = "9:16",
) -> str:
    """OpusClip-style render: cut → reframe → burn karaoke + hook (two ffmpeg passes)."""
    Path(os.path.dirname(output_path)).mkdir(parents=True, exist_ok=True)
    Path(temp_dir).mkdir(parents=True, exist_ok=True)

    if in_w is None or in_h is None:
        in_w, in_h = probe_resolution(video_path)

    duration = end - start

    tmp_cut = os.path.join(temp_dir, f"_cut_{Path(output_path).stem}.mp4")
    _cut_raw(video_path, start, duration, tmp_cut)

    fc, _vert = build_filter_graph(
        reframe=reframe,
        face_centers=face_centers,
        speaker_centers=speaker_centers,
        broll_placements=broll_placements,
        in_w=in_w,
        in_h=in_h,
        karaoke_ass_path=karaoke_ass_path,
        hook_text=hook_text,
        template=template,
        output_path=output_path,
        temp_dir=temp_dir,
        aspect_ratio=aspect_ratio,
        clip_duration=duration,
    )

    run_ffmpeg([
        "ffmpeg", "-y",
        "-i", tmp_cut,
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "0:a?",
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", "-crf", "23",
        "-movflags", "+faststart",
        output_path,
    ])

    if os.path.exists(tmp_cut):
        os.remove(tmp_cut)
    return output_path


def burn_subtitles(video_path: str, srt_path: str, output_path: str) -> str:
    """Burn a plain SRT into a video. Used by the legacy Streamlit app for
    optional 'subbed' downloads — Phase-3 karaoke goes through cut_clip."""
    run_ffmpeg([
        "ffmpeg", "-y",
        "-i", video_path,
        "-vf", f"subtitles={srt_path}:force_style='FontSize=18,PrimaryColour=&Hffffff&'",
        "-c:a", "copy",
        output_path,
    ])
    return output_path


# ── Stage A: cut with AV1 keyframe workaround ──────────────────────────────────

def _cut_raw(
    video_path: str,
    start: float,
    duration: float,
    output_path: str,
    preset: str = "fast",
    crf: int = 23,
) -> None:
    """Cut video with a 30s preseed buffer to handle AV1 keyframe gaps.

    Uses ``filter_complex`` trim/atrim to bypass ``-t`` errors on AV1 sources
    with negative-PTS audio. Falls back to slow output-side seeking if the
    fast path produces a near-empty file.
    """
    preseed = max(0.0, start - 30.0)
    fine = round(start - preseed, 6)

    fc = (
        f"[0:v]trim=start={fine}:duration={duration},setpts=PTS-STARTPTS[v];"
        f"[0:a]atrim=start={fine}:duration={duration},asetpts=PTS-STARTPTS[a]"
    )
    run_ffmpeg([
        "ffmpeg", "-y",
        "-ss", str(preseed),
        "-i", video_path,
        "-filter_complex", fc,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", preset, "-crf", str(crf),
        output_path,
    ])

    size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
    if size < 10_000:
        if os.path.exists(output_path):
            os.remove(output_path)
        run_ffmpeg([
            "ffmpeg", "-y",
            "-i", video_path,
            "-ss", str(start),
            "-t", str(duration),
            "-c:v", "libx264", "-c:a", "aac",
            "-preset", preset, "-crf", str(crf),
            output_path,
        ])


# ── Back-compat re-exports (existing tests + main.py import these names) ───────

# Public API
__all__ = [
    "cut_clip",
    "burn_subtitles",
    "export_srt",
    "sanitize_filename",
    "probe_resolution",
]

# Internal aliases preserved for the existing test suite
_build_filter_graph = build_filter_graph
_build_crop_expr = build_crop_expr
_ff_escape = ff_escape
_even = even
_srt_time = srt_time
_find_bold_font = find_bold_font
_write_hook_file = write_hook_file
_run_ffmpeg = run_ffmpeg
