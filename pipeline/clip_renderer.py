"""Single-clip render entrypoint.

Used by run_pipeline (loop) and by the rerender endpoint (one clip at a time).

Render policy and I/O knobs are bundled into :class:`RenderOptions` so adding
a new render-side flag is a one-line dataclass change instead of touching every
call site.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from typing import Any, Optional

from pipeline.face_tracker import find_speaker_centers, track_face_centers
from pipeline.subtitle_styler import generate_karaoke_ass
from pipeline.clipper import cut_clip, export_srt, sanitize_filename
from pipeline._filter_graph import resolve_target_dims
from pipeline._stitch import stitch_intro_outro
from pipeline._thumbnail import extract_thumbnail


@dataclass(frozen=True)
class RenderOptions:
    """Render-side knobs grouped together so the per-clip call site stays small."""
    reframe: str = "face"          # "face" | "blur" | "center" | "none"
    karaoke: bool = True
    hook_overlay: bool = True
    tracker: str = "auto"          # "auto" | "mediapipe" | "haar"
    template: dict[str, Any] | None = None
    output_dir: str = "output"
    temp_dir: str = "temp"
    aspect_ratio: str = "9:16"     # "9:16" | "1:1" | "16:9"

    def replace(self, **kw: Any) -> "RenderOptions":
        """Convenience wrapper around dataclasses.replace."""
        return replace(self, **kw)


def render_clip(
    *,
    video_path: str,
    start: float,
    end: float,
    highlight: dict[str, Any],
    index: int,
    in_w: int,
    in_h: int,
    segments: list[dict],
    words: list[dict],
    options: RenderOptions = RenderOptions(),
) -> dict[str, Any]:
    """Render one clip end-to-end and return its metadata dict.

    The highlight dict's title/hook/reason/scores/social-metadata flow into the
    result. Render policy (reframe / karaoke / hook overlay / tracker / template /
    paths) is supplied via ``options``.
    """
    title = str(highlight.get("title", f"Clip {index:02d}"))
    safe_title = sanitize_filename(title) or f"clip_{index:02d}"
    clip_filename = f"clip_{index:02d}_{safe_title}.mp4"
    clip_path = os.path.join(options.output_dir, clip_filename)

    is_vert = options.reframe in ("face", "blur", "center", "split", "multi")
    target_w, target_h = (
        resolve_target_dims(options.aspect_ratio, in_w, in_h)
        if is_vert
        else (in_w, in_h)
    )

    # Multi-speaker: detect static speaker centers up front; degrade to single-
    # face layout if we couldn't find at least 2 distinct speakers.
    speaker_centers: list[float] | None = None
    effective_reframe = options.reframe
    if options.reframe == "multi":
        speaker_centers = find_speaker_centers(
            video_path, start, end,
            sample_fps=1.0,
            tracker=options.tracker,
            max_speakers=2,
        )
        if len(speaker_centers) < 2:
            effective_reframe = "face"

    face_centers = None
    if effective_reframe in ("face", "split"):
        face_centers = track_face_centers(
            video_path, start, end,
            sample_fps=2.0,
            tracker=options.tracker,
        )

    karaoke_path: Optional[str] = None
    if options.karaoke and words:
        karaoke_path = os.path.join(
            options.temp_dir, f"_kara_{index:02d}_{safe_title}.ass"
        )
        generate_karaoke_ass(
            words, karaoke_path,
            clip_start=start, clip_end=end,
            width=target_w, height=target_h,
            template=options.template,
        )

    # B-roll placements (Phase 7) — picked up from highlight metadata. Empty
    # list disables the feature; missing entirely also disables.
    broll_placements = list(highlight.get("broll_placements") or [])

    hook = str(highlight.get("hook", ""))
    cut_clip(
        video_path, start, end, clip_path,
        reframe=effective_reframe,
        karaoke_ass_path=karaoke_path,
        hook_text=hook if options.hook_overlay else None,
        face_centers=face_centers,
        speaker_centers=speaker_centers,
        broll_placements=broll_placements,
        template=options.template,
        in_w=in_w, in_h=in_h,
        temp_dir=options.temp_dir,
        aspect_ratio=options.aspect_ratio,
    )

    # Optional intro/outro stitching (Phase 4) — runs only if the brand
    # template specifies one. Replaces clip_path in-place on success.
    if options.template:
        clip_path = stitch_intro_outro(
            clip_path,
            intro_path=str(options.template.get("intro_path") or ""),
            outro_path=str(options.template.get("outro_path") or ""),
            target_w=target_w, target_h=target_h,
            temp_dir=options.temp_dir,
        )

    clip_segments = [s for s in segments if s["end"] > start and s["start"] < end]
    srt_path = clip_path.replace(".mp4", ".srt")
    export_srt(clip_segments, srt_path, offset=start)

    # Thumbnail at midpoint — best-effort; "" if ffmpeg fails.
    thumb_path = extract_thumbnail(
        clip_path,
        clip_path.replace(".mp4", "_thumb.jpg"),
        at_seconds=(end - start) / 2.0,
    )

    overall = int(highlight.get("overall_score", highlight.get("virality_score", 0)) or 0)

    return {
        "index": index,
        "title": title,
        "hook": hook,
        "reason": str(highlight.get("reason", "")),
        # Sub-scores
        "hook_score": int(highlight.get("hook_score", 0) or 0),
        "flow_score": int(highlight.get("flow_score", 0) or 0),
        "value_score": int(highlight.get("value_score", 0) or 0),
        "trend_score": int(highlight.get("trend_score", 0) or 0),
        "overall_score": overall,
        "virality_score": overall,  # back-compat alias
        # Platform metadata
        "caption": str(highlight.get("caption", "")),
        "hashtags": list(highlight.get("hashtags") or []),
        "cta": str(highlight.get("cta", "")),
        # Timing / format
        "start": start,
        "end": end,
        "duration": round(end - start, 2),
        "format": options.aspect_ratio if is_vert else "16:9",
        "reframe": effective_reframe,
        "clip_path": clip_path,
        "srt_path": srt_path,
        "thumbnail_path": thumb_path,
        # Persist what was rendered so the dashboard / rerender can re-apply.
        "broll_placements": broll_placements,
    }
