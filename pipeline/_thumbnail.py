"""Thumbnail extraction — one ffmpeg call to grab a JPEG at clip midpoint.

Best-effort: if extraction fails, returns ``""`` so the renderer can keep
going. The dashboard handles the empty case by falling back to the video's
first frame.
"""
from __future__ import annotations

import os
from pathlib import Path

from ._render_utils import run_ffmpeg


def extract_thumbnail(clip_path: str, out_path: str, at_seconds: float) -> str:
    """Extract a single JPEG frame at ``at_seconds`` into the clip.

    Returns the output path on success, or ``""`` on failure. Output dir is
    created if it doesn't exist. JPEG quality 3 (≈0–31, lower = better) keeps
    the file small while staying sharp at typical card sizes.
    """
    Path(os.path.dirname(out_path)).mkdir(parents=True, exist_ok=True)
    try:
        run_ffmpeg([
            "ffmpeg", "-y",
            "-ss", str(max(0.0, float(at_seconds))),
            "-i", clip_path,
            "-frames:v", "1",
            "-q:v", "3",
            out_path,
        ])
    except Exception:
        return ""
    return out_path if os.path.exists(out_path) else ""
