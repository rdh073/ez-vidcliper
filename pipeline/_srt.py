"""SRT subtitle export — pure formatting, no ffmpeg."""
from __future__ import annotations

import os
from pathlib import Path


def export_srt(segments: list[dict], output_path: str, offset: float = 0.0) -> str:
    """Write segments as an SRT file rebased by ``offset`` seconds."""
    lines = []
    for i, seg in enumerate(segments, 1):
        start = max(0.0, seg["start"] - offset)
        end = max(0.0, seg["end"] - offset)
        lines.append(str(i))
        lines.append(f"{srt_time(start)} --> {srt_time(end)}")
        lines.append(seg["text"])
        lines.append("")

    Path(os.path.dirname(output_path)).mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return output_path


def srt_time(seconds: float) -> str:
    ms = int((seconds % 1) * 1000)
    s = int(seconds) % 60
    m = (int(seconds) // 60) % 60
    h = int(seconds) // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
