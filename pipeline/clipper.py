import subprocess
import os
import re
from pathlib import Path


def cut_clip(
    video_path: str,
    start: float,
    end: float,
    output_path: str,
    vertical: bool = False,
) -> str:
    """Potong video dari start ke end pake ffmpeg. Kalau vertical=True, output 9:16 dengan blur background."""
    Path(os.path.dirname(output_path)).mkdir(parents=True, exist_ok=True)
    duration = end - start

    if vertical:
        tmp_path = output_path.replace(".mp4", "_tmp.mp4")
        _cut_raw(video_path, start, duration, tmp_path, preset="ultrafast", crf=28)
        vf = (
            "split[fg][bg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=20:5[bg_blur];"
            "[fg]scale=1080:-2[fg_scaled];"
            "[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", tmp_path,
            "-vf", vf,
            "-c:v", "libx264", "-c:a", "aac",
            "-preset", "fast", "-crf", "23",
            output_path,
        ]
    else:
        _cut_raw(video_path, start, duration, output_path)

    if vertical:
        _run_ffmpeg(cmd)
        tmp_path = output_path.replace(".mp4", "_tmp.mp4")
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    return output_path


def _cut_raw(
    video_path: str,
    start: float,
    duration: float,
    output_path: str,
    preset: str = "fast",
    crf: int = 23,
) -> None:
    """
    Potong video dengan buffer preseed 30s untuk handle keyframe gap AV1.
    Pakai filter_complex trim/atrim eksplisit — bypass -t yang error pada AV1
    dengan audio PTS negatif.
    """
    # Buffer 30s sebelum start supaya keyframe AV1 pasti kena
    preseed = max(0.0, start - 30.0)
    fine = round(start - preseed, 6)

    fc = (
        f"[0:v]trim=start={fine}:duration={duration},setpts=PTS-STARTPTS[v];"
        f"[0:a]atrim=start={fine}:duration={duration},asetpts=PTS-STARTPTS[a]"
    )
    _run_ffmpeg([
        "ffmpeg", "-y",
        "-ss", str(preseed),
        "-i", video_path,
        "-filter_complex", fc,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", preset, "-crf", str(crf),
        output_path,
    ])

    # Validasi output tidak kosong
    size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
    if size < 10_000:
        # Fallback: accurate output seeking (lambat tapi pasti)
        os.remove(output_path) if os.path.exists(output_path) else None
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-i", video_path,
            "-ss", str(start),
            "-t", str(duration),
            "-c:v", "libx264", "-c:a", "aac",
            "-preset", preset, "-crf", str(crf),
            output_path,
        ])


def _run_ffmpeg(cmd: list) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg clip error: {result.stderr}")


def burn_subtitles(
    video_path: str,
    srt_path: str,
    output_path: str,
) -> str:
    """Burn subtitle SRT ke dalam video."""
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vf", f"subtitles={srt_path}:force_style='FontSize=18,PrimaryColour=&Hffffff&'",
        "-c:a", "copy",
        output_path,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg subtitle burn error: {result.stderr}")

    return output_path


def export_srt(segments: list[dict], output_path: str, offset: float = 0.0) -> str:
    """Export segments jadi file .srt dengan offset waktu."""
    lines = []
    for i, seg in enumerate(segments, 1):
        start = max(0.0, seg["start"] - offset)
        end = max(0.0, seg["end"] - offset)
        lines.append(str(i))
        lines.append(f"{_srt_time(start)} --> {_srt_time(end)}")
        lines.append(seg["text"])
        lines.append("")

    Path(os.path.dirname(output_path)).mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return output_path


def _srt_time(seconds: float) -> str:
    ms = int((seconds % 1) * 1000)
    s = int(seconds) % 60
    m = (int(seconds) // 60) % 60
    h = int(seconds) // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def sanitize_filename(name: str) -> str:
    return re.sub(r"[^\w\s-]", "", name).strip().replace(" ", "_")[:50]
