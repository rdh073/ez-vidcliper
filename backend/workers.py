"""Background job + clip workers — long-running tasks scheduled by routes.

Workers depend on the :class:`pipeline.contracts.PipelineRunner` Protocol rather
than ``main.run_pipeline_with_context`` directly. The default runner is the real
one; tests / alternate runtimes can call :func:`set_pipeline_runner` (or patch
``backend.workers._pipeline_runner``) to swap.
"""
from __future__ import annotations

import json
from typing import Any

from main import run_pipeline_with_context
from pipeline.contracts import PipelineRunner

from .job_store import JobStore


# Module-level injection point. Type-annotated as the Protocol so mismatched
# replacements are caught by static analysis; default is the concrete pipeline.
_pipeline_runner: PipelineRunner = run_pipeline_with_context


def set_pipeline_runner(runner: PipelineRunner) -> None:
    """Swap the pipeline runner (tests, alternate runtimes like Celery)."""
    global _pipeline_runner
    _pipeline_runner = runner


def get_pipeline_runner() -> PipelineRunner:
    return _pipeline_runner


# ── Job worker ─────────────────────────────────────────────────────────────────

def run_job(store: JobStore, job_id: str, settings: dict[str, Any]) -> None:
    """Execute the full pipeline for one job and persist results in the store."""
    store.mark_running(job_id, "Starting pipeline")

    def progress_sink(stage: str, percent: int, message: str) -> None:
        store.update_job(
            job_id,
            status="processing",
            progress=int(percent),
            message=f"{stage}: {message}",
        )

    template = None
    template_id = settings.get("template_id")
    if template_id is not None:
        template = store.get_template(int(template_id))

    try:
        result = _pipeline_runner(
            source=str(settings["source"]),
            num_clips=int(settings["num_clips"]),
            min_dur=int(settings["min_dur"]),
            max_dur=int(settings["max_dur"]),
            reframe=str(settings["reframe"]),
            aspect_ratio=str(settings.get("aspect_ratio", "9:16")),
            tracker=str(settings.get("tracker", "auto")),
            karaoke=bool(settings["karaoke"]),
            hook_overlay=bool(settings["hook_overlay"]),
            template=template,
            output_dir=str(settings["output_dir"]),
            temp_dir=str(settings["temp_dir"]),
            user_prompt=settings.get("user_prompt"),
            transcriber=settings.get("transcriber"),
            llm_provider=settings.get("llm_provider"),
            llm_model=settings.get("llm_model"),
            on_progress=progress_sink,
        )
    except Exception as exc:
        store.fail_job(job_id, str(exc))
        return

    store.save_job_context(
        job_id,
        video_path=result["video_path"],
        transcript=result["transcript"],
        scenes=result["scenes"],
        in_w=result["in_w"],
        in_h=result["in_h"],
    )
    store.complete_job(job_id, result["clips"])


# ── Single-clip rerender worker ────────────────────────────────────────────────

def rerender_clip(store: JobStore, clip_id: int) -> None:
    """Re-render a single clip using persisted job context."""
    from pipeline.clip_renderer import RenderOptions, render_clip

    clip = store.get_clip(clip_id)
    if clip is None:
        return
    job = store.get_job(clip["job_id"])
    if job is None or not job.get("video_path"):
        return

    transcript = json.loads(job.get("transcript_json") or '{"segments":[],"words":[]}')
    settings = job.get("settings", {})

    template = None
    template_id = settings.get("template_id")
    if template_id is not None:
        template = store.get_template(int(template_id))

    highlight = _hydrate_highlight(clip)
    options = RenderOptions(
        reframe=str(clip.get("reframe") or settings.get("reframe", "face")),
        aspect_ratio=str(settings.get("aspect_ratio", "9:16")),
        karaoke=bool(settings.get("karaoke", True)),
        hook_overlay=bool(settings.get("hook_overlay", True)),
        tracker=str(settings.get("tracker", "auto")),
        template=template,
        output_dir=str(settings.get("output_dir", "output")),
        temp_dir=str(settings.get("temp_dir", "temp")),
    )

    try:
        new_info = render_clip(
            video_path=str(job["video_path"]),
            start=float(clip["start"]),
            end=float(clip["end"]),
            highlight=highlight,
            index=int(clip["clip_index"]),
            in_w=int(job["in_w"] or 1920),
            in_h=int(job["in_h"] or 1080),
            segments=transcript.get("segments", []),
            words=transcript.get("words", []),
            options=options,
        )
    except Exception as exc:
        store.update_clip(clip_id, metadata_json=json.dumps({"error": str(exc)}))
        return

    store.update_clip(
        clip_id,
        clip_path=new_info["clip_path"],
        srt_path=new_info["srt_path"],
        thumbnail_path=str(new_info.get("thumbnail_path", "")),
        duration=new_info["duration"],
        format=new_info["format"],
        reframe=new_info["reframe"],
        metadata_json=json.dumps(new_info, ensure_ascii=False),
    )


def _hydrate_highlight(clip: dict[str, Any]) -> dict[str, Any]:
    """Reconstruct an upstream-shaped highlight dict from a persisted clip row."""
    persisted = clip.get("metadata") or {}
    return {
        "title": clip["title"],
        "hook": clip["hook"],
        "reason": clip.get("reason", ""),
        "hook_score": persisted.get("hook_score", 0),
        "flow_score": persisted.get("flow_score", 0),
        "value_score": persisted.get("value_score", 0),
        "trend_score": persisted.get("trend_score", 0),
        "overall_score": clip.get("virality_score", 0),
        "virality_score": clip.get("virality_score", 0),
        "caption": persisted.get("caption", ""),
        "hashtags": persisted.get("hashtags") or [],
        "cta": persisted.get("cta", ""),
        # Phase 7 — preserve any B-roll the user attached so rerender keeps it
        "broll_placements": persisted.get("broll_placements") or [],
    }
