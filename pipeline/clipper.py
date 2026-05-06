import subprocess
import os
import re
import json
import math
import hashlib
from pathlib import Path


# ── Public API ─────────────────────────────────────────────────────────────────

def cut_clip(
    video_path: str,
    start: float,
    end: float,
    output_path: str,
    *,
    reframe: str = "face",          # "face" | "blur" | "center" | "none"
    karaoke_ass_path: str | None = None,
    hook_text: str | None = None,
    face_centers: list[tuple[float, float]] | None = None,
    template: dict | None = None,
    in_w: int | None = None,
    in_h: int | None = None,
    temp_dir: str = "temp",
) -> str:
    """
    OpusClip-style cut: cut → reframe → burn karaoke + hook.
    Always two ffmpeg passes (Stage A: AV1-safe cut, Stage B: render).
    """
    Path(os.path.dirname(output_path)).mkdir(parents=True, exist_ok=True)
    Path(temp_dir).mkdir(parents=True, exist_ok=True)

    if in_w is None or in_h is None:
        in_w, in_h = probe_resolution(video_path)

    duration = end - start

    # Stage A: AV1-safe cut → tmp
    tmp_cut = os.path.join(temp_dir, f"_cut_{Path(output_path).stem}.mp4")
    _cut_raw(video_path, start, duration, tmp_cut)

    # Stage B: render with reframe + karaoke + hook
    fc, vert = _build_filter_graph(
        reframe=reframe,
        face_centers=face_centers,
        in_w=in_w,
        in_h=in_h,
        karaoke_ass_path=karaoke_ass_path,
        hook_text=hook_text,
        template=template,
        output_path=output_path,
        temp_dir=temp_dir,
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", tmp_cut,
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "0:a?",
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", "-crf", "23",
        "-movflags", "+faststart",
        output_path,
    ]
    _run_ffmpeg(cmd)

    if os.path.exists(tmp_cut):
        os.remove(tmp_cut)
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
    """
    Cut video with 30s preseed buffer to handle AV1 keyframe gaps.
    Uses filter_complex trim/atrim to bypass -t errors on AV1 with negative-PTS audio.
    """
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

    size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
    if size < 10_000:
        # Fallback: accurate output seeking (slow but reliable)
        if os.path.exists(output_path):
            os.remove(output_path)
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-i", video_path,
            "-ss", str(start),
            "-t", str(duration),
            "-c:v", "libx264", "-c:a", "aac",
            "-preset", preset, "-crf", str(crf),
            output_path,
        ])


# ── Stage B: filter graph builder ──────────────────────────────────────────────

def _build_filter_graph(
    *,
    reframe: str,
    face_centers,
    in_w: int,
    in_h: int,
    karaoke_ass_path: str | None,
    hook_text: str | None,
    template: dict | None = None,
    output_path: str,
    temp_dir: str,
) -> tuple[str, bool]:
    """
    Build a filter_complex graph that takes [0:v] and produces [vout].
    Returns (graph_string, is_vertical).
    """
    is_vert = reframe in ("face", "blur", "center")

    if is_vert:
        target_w, target_h = 1080, 1920
        crop_w = _even(int(in_h * 9 / 16))
    else:
        target_w, target_h = in_w, in_h
        crop_w = in_w

    chain: list[str] = []

    # 1) Reframe segment — always ends with label [vbase]
    if reframe == "face":
        x_expr = _build_crop_expr(face_centers or [], in_w, crop_w)
        chain.append(
            f"[0:v]crop={crop_w}:{in_h}:{x_expr}:0,"
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:black[vbase]"
        )
    elif reframe == "center":
        chain.append(
            f"[0:v]crop={crop_w}:{in_h}:(iw-{crop_w})/2:0,"
            f"scale={target_w}:{target_h}[vbase]"
        )
    elif reframe == "blur":
        # split → blur background, scaled foreground, overlay
        chain.append(
            "[0:v]split[fg0][bg0];"
            f"[bg0]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},boxblur=20:5[bgblur];"
            f"[fg0]scale={target_w}:-2[fgs];"
            "[bgblur][fgs]overlay=(W-w)/2:(H-h)/2[vbase]"
        )
    else:  # "none" — keep original frame
        chain.append("[0:v]null[vbase]")

    # 2) Hook overlay (optional)
    last_label = "vbase"
    if hook_text and hook_text.strip():
        font = _find_bold_font()
        if font is not None:
            hook_file = _write_hook_file(hook_text, output_path, temp_dir)
            tpl = template or {}
            default_size_pct = 0.055 if is_vert else 0.07
            size_pct = float(tpl.get("hook_font_size_pct") or default_size_pct)
            box_alpha = float(tpl.get("hook_box_alpha") if tpl.get("hook_box_alpha") is not None else 0.55)
            box_alpha = max(0.0, min(1.0, box_alpha))

            font_size = max(16, int(round(target_h * size_pct)))
            box_pad = int(font_size * 0.35)
            border_w = max(3, font_size // 18)
            y_pos = f"h*{0.07 if is_vert else 0.06}"
            drawtext = (
                f"drawtext="
                f"fontfile={_ff_escape(font)}:"
                f"textfile={_ff_escape(hook_file)}:"
                f"reload=0:"
                f"fontsize={font_size}:"
                f"fontcolor=white:"
                f"borderw={border_w}:bordercolor=black:"
                f"box=1:boxcolor=black@{box_alpha:.2f}:boxborderw={box_pad}:"
                f"x=(w-text_w)/2:y={y_pos}:"
                f"enable='between(t,0,2.5)'"
            )
            chain.append(f"[{last_label}]{drawtext}[vhk]")
            last_label = "vhk"

    # 3) Karaoke ASS subtitles (optional)
    if karaoke_ass_path and os.path.exists(karaoke_ass_path):
        ass_arg = f"ass={_ff_escape(karaoke_ass_path)}"
        chain.append(f"[{last_label}]{ass_arg}[vout]")
        last_label = "vout"

    if last_label != "vout":
        chain.append(f"[{last_label}]null[vout]")

    return ";".join(chain), is_vert


# ── Crop expression for face-tracked smart pan ─────────────────────────────────

def _build_crop_expr(
    samples: list[tuple[float, float]],
    in_w: int,
    crop_w: int,
) -> str:
    """
    Build ffmpeg expression for crop x as a piecewise-linear function of t.
    samples: [(t_clip_seconds, x_center_normalized_0_1)]
    """
    max_x = max(0, in_w - crop_w)

    def to_x(c_norm: float) -> float:
        return max(0.0, min(float(max_x), c_norm * in_w - crop_w / 2.0))

    if not samples:
        return f"{max_x / 2:.2f}"

    # Decimate if too many anchors
    if len(samples) > 30:
        factor = math.ceil(len(samples) / 30)
        samples = samples[::factor]

    if len(samples) == 1:
        return f"{to_x(samples[0][1]):.2f}"

    parts: list[str] = []
    first_t = samples[0][0]
    last_t = samples[-1][0]
    parts.append(f"lt(t\\,{first_t:.3f})*{to_x(samples[0][1]):.2f}")
    parts.append(f"gte(t\\,{last_t:.3f})*{to_x(samples[-1][1]):.2f}")

    for i in range(len(samples) - 1):
        t0, c0 = samples[i]
        t1, c1 = samples[i + 1]
        if t1 <= t0:
            continue
        x0 = to_x(c0)
        x1 = to_x(c1)
        slope = (x1 - x0) / (t1 - t0)
        # half-open interval [t0, t1) so segments don't double-add at boundaries
        term = (
            f"(gte(t\\,{t0:.3f})*lt(t\\,{t1:.3f}))*"
            f"({x0:.2f}+({slope:.4f})*(t-{t0:.3f}))"
        )
        parts.append(term)

    return "'" + "+".join(parts) + "'"


# ── ffprobe helper ─────────────────────────────────────────────────────────────

def probe_resolution(video_path: str) -> tuple[int, int]:
    """Return (width, height) using ffprobe."""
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
        return 1920, 1080  # safe default


# ── Misc helpers ───────────────────────────────────────────────────────────────

def _even(n: int) -> int:
    return n if n % 2 == 0 else n - 1


def _ff_escape(s: str) -> str:
    """Escape a value for use inside an ffmpeg filter argument."""
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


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


def _find_bold_font() -> str | None:
    for p in _FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def _write_hook_file(text: str, output_path: str, temp_dir: str) -> str:
    digest = hashlib.md5(output_path.encode()).hexdigest()[:8]
    path = os.path.join(temp_dir, f"_hook_{digest}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.strip().upper())
    return path


def _run_ffmpeg(cmd: list) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg error: {result.stderr[-1500:]}")


# ── SRT export (kept for legacy / download convenience) ────────────────────────

def burn_subtitles(video_path: str, srt_path: str, output_path: str) -> str:
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vf", f"subtitles={srt_path}:force_style='FontSize=18,PrimaryColour=&Hffffff&'",
        "-c:a", "copy",
        output_path,
    ]
    _run_ffmpeg(cmd)
    return output_path


def export_srt(segments: list[dict], output_path: str, offset: float = 0.0) -> str:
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
