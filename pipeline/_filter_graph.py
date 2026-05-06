"""Pure ffmpeg ``filter_complex`` graph construction — no subprocess calls.

Split out of clipper.py so the graph builder is independently testable and the
``cut_clip`` orchestrator stays focused on cut-then-render plumbing.
"""
from __future__ import annotations

import math
import os
from typing import Optional

from ._render_utils import even, ff_escape, find_bold_font, write_hook_file


# Output dimensions per aspect-ratio preset (Phase 4).
ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}


def resolve_target_dims(aspect_ratio: str, in_w: int, in_h: int) -> tuple[int, int]:
    """Return ``(target_w, target_h)`` for a given aspect preset.

    Unknown / explicit ``"source"`` falls back to the input's dimensions.
    """
    if aspect_ratio in ASPECT_PRESETS:
        return ASPECT_PRESETS[aspect_ratio]
    return in_w, in_h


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
    aspect_ratio: str = "9:16",
    clip_duration: float | None = None,
    speaker_centers: list[float] | None = None,
    broll_placements: list[dict] | None = None,
) -> tuple[str, bool]:
    """Build a ``filter_complex`` graph that takes [0:v] and produces [vout].

    ``aspect_ratio`` ∈ ``{"9:16","1:1","16:9"}`` selects the output canvas;
    when ``reframe="none"`` the source dimensions win regardless.

    ``clip_duration`` (seconds) is required when the brand template carries a
    ``cta_text`` so the CTA drawtext can fade in for the last N seconds via
    ``enable='gte(t,duration-cta_duration_s)'``.

    ``speaker_centers`` is required for ``reframe="multi"`` — a list of 1-2
    static x-center positions (normalized 0..1) sorted left→right. If only one
    is provided the function silently degrades to single-face layout.

    Returns ``(graph_string, is_vertical)``.
    """
    is_vert = reframe in ("face", "blur", "center", "split", "multi")

    # Multi-speaker layout silently degrades to single-face if only one
    # speaker was detected — the upstream caller passes whatever the tracker
    # returned.
    if reframe == "multi" and (not speaker_centers or len(speaker_centers) < 2):
        reframe = "face"

    if is_vert:
        target_w, target_h = resolve_target_dims(aspect_ratio, in_w, in_h)
        # Crop width is derived from output aspect ratio so 1:1 / 16:9 don't
        # over-crop a horizontal source.
        crop_w = even(int(in_h * target_w / target_h))
        crop_w = min(crop_w, in_w)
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
    elif reframe == "split":
        # Podcast / screencast layout: top = downscaled full source (context),
        # bottom = face-tracked tight crop. 40/60 split favors the speaker.
        top_h = even(int(target_h * 0.40))
        bot_h = target_h - top_h
        x_expr = build_crop_expr(face_centers or [], in_w, crop_w)
        chain.append(
            "[0:v]split[ctx][det];"
            f"[ctx]scale={target_w}:-2,"
            f"pad={target_w}:{top_h}:(ow-iw)/2:(oh-ih)/2:black[topctx];"
            f"[det]crop={crop_w}:{in_h}:{x_expr}:0,"
            f"scale={target_w}:{bot_h}[botface];"
            "[topctx][botface]vstack[vbase]"
        )
    elif reframe == "multi":
        # Two speakers stacked. speaker_centers is sorted left→right; we crop
        # the source twice (centered on each speaker) and stack the crops.
        half_h = even(target_h // 2)
        # 50/50 vertical stack.
        sc = list(speaker_centers or [])
        x1 = _static_crop_x(sc[0], in_w, crop_w)
        x2 = _static_crop_x(sc[1], in_w, crop_w)
        chain.append(
            "[0:v]split[s1][s2];"
            f"[s1]crop={crop_w}:{in_h}:{x1}:0,"
            f"scale={target_w}:{half_h}[top];"
            f"[s2]crop={crop_w}:{in_h}:{x2}:0,"
            f"scale={target_w}:{target_h - half_h}[bot];"
            "[top][bot]vstack[vbase]"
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
        chain.append(f"[{last_label}]{ass_arg}[vkar]")
        last_label = "vkar"

    # 3.5) B-roll overlays (Phase 7) — each placement loads via `movie`,
    # crossfades 0.3s in/out, then overlays for [start_t, end_t] of the clip.
    for i, p in enumerate(broll_placements or []):
        asset_path = str(p.get("asset_path") or "").strip()
        if not asset_path or not os.path.exists(asset_path):
            continue
        start_t = max(0.0, float(p.get("start_t", 0.0)))
        end_t = max(start_t + 0.5, float(p.get("end_t", start_t + 3.0)))
        dur = end_t - start_t
        opacity = max(0.0, min(1.0, float(p.get("opacity", 1.0))))
        scale_pct = max(0.1, min(1.0, float(p.get("scale_pct", 1.0))))
        broll_w = max(8, int(round(target_w * scale_pct)))
        fade_d = min(0.3, dur / 4.0)  # cap fade so very short windows still work
        # Shift the broll's PTS so its own t=0 maps to output t=start_t; that
        # way fade_in starts when the overlay first mixes in.
        chain.append(
            f"movie={ff_escape(asset_path)},"
            f"trim=duration={dur:.3f},"
            f"setpts=PTS-STARTPTS+{start_t:.3f}/TB,"
            "format=rgba,"
            f"fade=t=in:st={start_t:.3f}:d={fade_d:.3f}:alpha=1,"
            f"fade=t=out:st={(end_t - fade_d):.3f}:d={fade_d:.3f}:alpha=1,"
            f"colorchannelmixer=aa={opacity:.2f},"
            f"scale={broll_w}:-1[brl{i}]"
        )
        next_label = f"vbrl{i}"
        chain.append(
            f"[{last_label}][brl{i}]"
            f"overlay=(W-w)/2:(H-h)/2:"
            f"enable='between(t,{start_t:.3f},{end_t:.3f})'[{next_label}]"
        )
        last_label = next_label

    # 4) Logo overlay (Phase 4) — uses ffmpeg `movie` virtual source so the
    # caller doesn't need to add a second -i input.
    tpl = template or {}
    logo_path = str(tpl.get("logo_path") or "").strip()
    if logo_path and os.path.exists(logo_path):
        logo_w = max(8, int(round(target_w * float(tpl.get("logo_scale_pct") or 0.08))))
        logo_opacity = max(0.0, min(1.0, float(tpl.get("logo_opacity") or 0.85)))
        margin = max(8, target_w // 60)
        x_expr, y_expr = _logo_xy(
            str(tpl.get("logo_position") or "top-right"), margin
        )
        # Load the logo as a virtual source, scale it, premultiply alpha by the
        # configured opacity, then overlay onto the current chain head.
        chain.append(
            f"movie={ff_escape(logo_path)},format=rgba,"
            f"scale={logo_w}:-1,"
            f"colorchannelmixer=aa={logo_opacity:.2f}[logo]"
        )
        chain.append(f"[{last_label}][logo]overlay={x_expr}:{y_expr}[vlogo]")
        last_label = "vlogo"

    # 5) CTA drawtext (Phase 4) — bottom-center, last N seconds.
    cta_text = str(tpl.get("cta_text") or "").strip()
    cta_duration = float(tpl.get("cta_duration_s") or 3.0)
    if cta_text and cta_duration > 0:
        font = find_bold_font()
        if font is not None:
            cta_file = _write_cta_file(cta_text, output_path, temp_dir)
            cta_size = max(14, int(round(target_h * 0.035)))
            cta_pad = int(cta_size * 0.5)
            cta_border = max(2, cta_size // 20)
            # CTA shows for the last `cta_duration` seconds. If clip_duration
            # is unknown (rerender from a partial context), fall back to a
            # generous always-on tail by using `gte(t,0)`-style enable=1.
            if clip_duration is None or clip_duration <= 0:
                enable = "1"
            else:
                start_t = max(0.0, float(clip_duration) - float(cta_duration))
                enable = f"gte(t,{start_t:.3f})"
            cta_drawtext = (
                f"drawtext="
                f"fontfile={ff_escape(font)}:"
                f"textfile={ff_escape(cta_file)}:"
                f"reload=0:"
                f"fontsize={cta_size}:"
                f"fontcolor=white:"
                f"borderw={cta_border}:bordercolor=black:"
                f"box=1:boxcolor=black@0.55:boxborderw={cta_pad}:"
                f"x=(w-text_w)/2:y=h-text_h-{cta_pad * 2}:"
                f"enable='{enable}'"
            )
            chain.append(f"[{last_label}]{cta_drawtext}[vcta]")
            last_label = "vcta"

    if last_label != "vout":
        chain.append(f"[{last_label}]null[vout]")

    return ";".join(chain), is_vert


def _static_crop_x(center_norm: float, in_w: int, crop_w: int) -> str:
    """Return a literal ffmpeg x value for a static crop centered on a speaker.

    Clamps to ``[0, in_w - crop_w]`` so the crop never runs off the left/right
    edge of the source frame.
    """
    max_x = max(0, in_w - crop_w)
    cx = max(0.0, min(1.0, float(center_norm)))
    x = max(0.0, min(float(max_x), cx * in_w - crop_w / 2.0))
    return f"{x:.2f}"


def _logo_xy(position: str, margin: int) -> tuple[str, str]:
    """Map a position name to ffmpeg overlay x/y expressions."""
    pos = (position or "top-right").lower()
    if pos == "top-left":
        return f"{margin}", f"{margin}"
    if pos == "bottom-left":
        return f"{margin}", f"H-h-{margin}"
    if pos == "bottom-right":
        return f"W-w-{margin}", f"H-h-{margin}"
    # default: top-right
    return f"W-w-{margin}", f"{margin}"


def _write_cta_file(text: str, output_path: str, temp_dir: str) -> str:
    """Persist CTA text to a temp file (avoids ffmpeg arg escaping)."""
    import hashlib
    digest = hashlib.md5((output_path + "::cta").encode()).hexdigest()[:8]
    path = os.path.join(temp_dir, f"_cta_{digest}.txt")
    os.makedirs(temp_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.strip())
    return path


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
