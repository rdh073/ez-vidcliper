"""Pure ffmpeg ``filter_complex`` graph construction — no subprocess calls.

Split out of clipper.py so the graph builder is independently testable and the
``cut_clip`` orchestrator stays focused on cut-then-render plumbing.
"""
from __future__ import annotations

import math
import os
from typing import Optional

from ._render_utils import even, ff_escape, find_bold_font, write_hook_file


def build_filter_graph(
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
    """Build a ``filter_complex`` graph that takes [0:v] and produces [vout].

    Returns ``(graph_string, is_vertical)``.
    """
    is_vert = reframe in ("face", "blur", "center")

    if is_vert:
        target_w, target_h = 1080, 1920
        crop_w = even(int(in_h * 9 / 16))
    else:
        target_w, target_h = in_w, in_h
        crop_w = in_w

    chain: list[str] = []

    # 1) Reframe segment — always ends with label [vbase]
    if reframe == "face":
        x_expr = build_crop_expr(face_centers or [], in_w, crop_w)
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
        font = find_bold_font()
        if font is not None:
            hook_file = write_hook_file(hook_text, output_path, temp_dir)
            tpl = template or {}
            default_size_pct = 0.055 if is_vert else 0.07
            size_pct = float(tpl.get("hook_font_size_pct") or default_size_pct)
            box_alpha = float(
                tpl.get("hook_box_alpha")
                if tpl.get("hook_box_alpha") is not None
                else 0.55
            )
            box_alpha = max(0.0, min(1.0, box_alpha))

            font_size = max(16, int(round(target_h * size_pct)))
            box_pad = int(font_size * 0.35)
            border_w = max(3, font_size // 18)
            y_pos = f"h*{0.07 if is_vert else 0.06}"
            drawtext = (
                f"drawtext="
                f"fontfile={ff_escape(font)}:"
                f"textfile={ff_escape(hook_file)}:"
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
        ass_arg = f"ass={ff_escape(karaoke_ass_path)}"
        chain.append(f"[{last_label}]{ass_arg}[vout]")
        last_label = "vout"

    if last_label != "vout":
        chain.append(f"[{last_label}]null[vout]")

    return ";".join(chain), is_vert


def build_crop_expr(
    samples: list[tuple[float, float]],
    in_w: int,
    crop_w: int,
) -> str:
    """Build an ffmpeg expression for crop x as a piecewise-linear function of t.

    ``samples`` is ``[(t_clip_seconds, x_center_normalized_0_1), ...]``.
    """
    max_x = max(0, in_w - crop_w)

    def to_x(c_norm: float) -> float:
        return max(0.0, min(float(max_x), c_norm * in_w - crop_w / 2.0))

    if not samples:
        return f"{max_x / 2:.2f}"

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
        term = (
            f"(gte(t\\,{t0:.3f})*lt(t\\,{t1:.3f}))*"
            f"({x0:.2f}+({slope:.4f})*(t-{t0:.3f}))"
        )
        parts.append(term)

    return "'" + "+".join(parts) + "'"
