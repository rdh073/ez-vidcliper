"""Intro / outro stitching pass.

Run after a clip is rendered to optionally prepend an intro and/or append an
outro. Sources are normalized to the clip's resolution + 30 fps + AAC stereo
so the concat demuxer can splice without re-encoding the body — and falls
back to a filter-concat re-encode if stream params still mismatch.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ._render_utils import run_ffmpeg


def stitch_intro_outro(
    clip_path: str,
    *,
    intro_path: str,
    outro_path: str,
    target_w: int,
    target_h: int,
    temp_dir: str,
) -> str:
    """Stitch ``intro + clip + outro`` and return the resulting path.

    If neither ``intro_path`` nor ``outro_path`` is set (or files don't exist),
    returns ``clip_path`` unchanged. On any ffmpeg failure, also returns the
    original clip — Phase 4 templates are non-essential, so a stitching error
    must not break the pipeline.

    The stitched file replaces the original at ``clip_path`` so callers don't
    need to track a new path.
    """
    intro = intro_path.strip() if intro_path else ""
    outro = outro_path.strip() if outro_path else ""
    intro_ok = bool(intro) and os.path.exists(intro)
    outro_ok = bool(outro) and os.path.exists(outro)
    if not (intro_ok or outro_ok):
        return clip_path

    try:
        Path(temp_dir).mkdir(parents=True, exist_ok=True)
        normalized: list[str] = []
        if intro_ok:
            normalized.append(_normalize(intro, target_w, target_h, temp_dir, "intro"))
        normalized.append(clip_path)
        if outro_ok:
            normalized.append(_normalize(outro, target_w, target_h, temp_dir, "outro"))

        stitched = os.path.join(temp_dir, f"_stitched_{Path(clip_path).stem}.mp4")
        _concat_filter(normalized, stitched)
        os.replace(stitched, clip_path)
        # Tidy up the normalized intro/outro temps; keep the clip itself.
        for p in normalized:
            if p != clip_path and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
    except Exception:
        # Stitching is best-effort — a failure leaves the original clip in place.
        return clip_path

    return clip_path


def _normalize(
    src: str, target_w: int, target_h: int, temp_dir: str, tag: str,
) -> str:
    """Re-encode an intro/outro into a known-good format that matches the clip.

    Same dims, 30 fps, yuv420p, AAC 48 kHz stereo. Uses ``aevalsrc`` to inject
    a silent audio track if the source has none — concat demuxer requires
    every input to have the same stream layout.
    """
    out = os.path.join(temp_dir, f"_norm_{tag}_{Path(src).stem}.mp4")
    has_audio = _probe_has_audio(src)
    if has_audio:
        run_ffmpeg([
            "ffmpeg", "-y", "-i", src,
            "-vf", (
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
                f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:black,fps=30,"
                "format=yuv420p"
            ),
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            out,
        ])
    else:
        run_ffmpeg([
            "ffmpeg", "-y",
            "-i", src,
            "-f", "lavfi", "-t", "60", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-vf", (
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
                f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:black,fps=30,"
                "format=yuv420p"
            ),
            "-shortest",
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            out,
        ])
    return out


def _concat_filter(parts: list[str], output: str) -> None:
    """Concat with the filter graph (re-encodes once, but tolerates any
    residual mismatch between sources)."""
    inputs: list[str] = []
    for p in parts:
        inputs.extend(["-i", p])
    n = len(parts)
    chains = "".join(f"[{i}:v:0][{i}:a:0]" for i in range(n))
    fc = f"{chains}concat=n={n}:v=1:a=1[v][a]"
    run_ffmpeg([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", fc,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        output,
    ])


def _probe_has_audio(path: str) -> bool:
    """True if ffprobe reports at least one audio stream."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "a",
            "-show_entries", "stream=index",
            "-of", "csv=p=0",
            path,
        ],
        capture_output=True, text=True,
    )
    return bool(result.stdout.strip())
