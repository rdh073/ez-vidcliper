"""Tiny render-side helpers: ffmpeg-arg escaping, font discovery, filename safety."""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import json


def even(n: int) -> int:
    """Round down to the nearest even integer (h264 dim requirement)."""
    return n if n % 2 == 0 else n - 1


def ff_escape(s: str) -> str:
    """Escape a value for use inside an ffmpeg filter argument."""
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def sanitize_filename(name: str) -> str:
    """Return a filesystem-safe slug, capped at 50 chars."""
    return re.sub(r"[^\w\s-]", "", name).strip().replace(" ", "_")[:50]


_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def find_bold_font() -> str | None:
    """Return the first system bold-sans font path that exists, or None."""
    for p in _FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def write_hook_file(text: str, output_path: str, temp_dir: str) -> str:
    """Persist hook overlay text to a temp file (avoids ffmpeg arg escaping hell)."""
    digest = hashlib.md5(output_path.encode()).hexdigest()[:8]
    path = os.path.join(temp_dir, f"_hook_{digest}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.strip().upper())
    return path


def run_ffmpeg(cmd: list) -> None:
    """Run an ffmpeg command, raising RuntimeError with last 1500 stderr chars on failure."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg error: {result.stderr[-1500:]}")


def probe_resolution(video_path: str) -> tuple[int, int]:
    """Return (width, height) using ffprobe. Falls back to 1920x1080 on failure."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "json",
            video_path,
        ],
        capture_output=True, text=True,
    )
    try:
        data = json.loads(result.stdout)
        s = data["streams"][0]
        return int(s["width"]), int(s["height"])
    except Exception:
        return 1920, 1080
