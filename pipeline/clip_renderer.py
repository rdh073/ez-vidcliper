"""Single-clip render entrypoint.

Used by run_pipeline (loop) and by the rerender endpoint (one clip at a time).
"""
import os
from typing import Any, Optional

from pipeline.face_tracker import track_face_centers
from pipeline.subtitle_styler import generate_karaoke_ass
from pipeline.clipper import cut_clip, export_srt, sanitize_filename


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
    reframe: str = "face",
    karaoke: bool = True,
    hook_overlay: bool = True,
    tracker: str = "auto",
    template: Optional[dict[str, Any]] = None,
    output_dir: str = "output",
    temp_dir: str = "temp",
) -> dict[str, Any]:
    """Render one clip end-to-end and return its metadata dict.

    The highlight dict's title/hook/reason/scores/social-metadata flow into the result.
    """
    title = str(highlight.get("title", f"Clip {index:02d}"))
    safe_title = sanitize_filename(title) or f"clip_{index:02d}"
    clip_filename = f"clip_{index:02d}_{safe_title}.mp4"
    clip_path = os.path.join(output_dir, clip_filename)

    is_vert = reframe in ("face", "blur", "center")
    target_w, target_h = (1080, 1920) if is_vert else (in_w, in_h)

    face_centers = None
    if reframe == "face":
        face_centers = track_face_centers(
            video_path, start, end, sample_fps=2.0, tracker=tracker,
        )

    karaoke_path: Optional[str] = None
    if karaoke and words:
        karaoke_path = os.path.join(temp_dir, f"_kara_{index:02d}_{safe_title}.ass")
        generate_karaoke_ass(
            words, karaoke_path,
            clip_start=start, clip_end=end,
            width=target_w, height=target_h,
            template=template,
        )

    hook = str(highlight.get("hook", ""))
    cut_clip(
        video_path, start, end, clip_path,
        reframe=reframe,
        karaoke_ass_path=karaoke_path,
        hook_text=hook if hook_overlay else None,
        face_centers=face_centers,
        template=template,
        in_w=in_w, in_h=in_h,
        temp_dir=temp_dir,
    )

    clip_segments = [s for s in segments if s["end"] > start and s["start"] < end]
    srt_path = clip_path.replace(".mp4", ".srt")
    export_srt(clip_segments, srt_path, offset=start)

    overall = int(highlight.get("overall_score", highlight.get("virality_score", 0)) or 0)

    return {
        "index": index,
        "title": title,
        "hook": hook,
        "reason": str(highlight.get("reason", "")),
        # Sub-scores (Phase 5)
        "hook_score": int(highlight.get("hook_score", 0) or 0),
        "flow_score": int(highlight.get("flow_score", 0) or 0),
        "value_score": int(highlight.get("value_score", 0) or 0),
        "trend_score": int(highlight.get("trend_score", 0) or 0),
        "overall_score": overall,
        "virality_score": overall,  # back-compat alias
        # Platform metadata (Phase 5)
        "caption": str(highlight.get("caption", "")),
        "hashtags": list(highlight.get("hashtags") or []),
        "cta": str(highlight.get("cta", "")),
        # Timing / format
        "start": start,
        "end": end,
        "duration": round(end - start, 2),
        "format": "9:16" if is_vert else "16:9",
        "reframe": reframe,
        "clip_path": clip_path,
        "srt_path": srt_path,
    }
