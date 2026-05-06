from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from main import run_pipeline_with_context

from .job_store import JobStore, TERMINAL_STATUSES


store = JobStore()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.init_schema()
    yield


app = FastAPI(
    title="VidCliper AI API",
    description="Local-first job API for the VidCliper video pipeline.",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — local-first dashboard runs on the same machine; allow common Vite ports.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CreateJobRequest(BaseModel):
    source: str = Field(..., min_length=1, description="YouTube URL or local video path")
    num_clips: int = Field(5, ge=1, le=20)
    min_dur: int = Field(30, ge=5, le=600)
    max_dur: int = Field(90, ge=5, le=900)
    reframe: Literal["face", "blur", "center", "none"] = "face"
    tracker: Literal["auto", "mediapipe", "haar"] = "auto"
    karaoke: bool = True
    hook_overlay: bool = True
    user_prompt: str | None = Field(
        None,
        max_length=1000,
        description="Optional natural-language guidance for highlight selection",
    )
    template_id: int | None = Field(
        None,
        description="Optional brand_templates.id to apply caption styling",
    )
    output_dir: str | None = None
    temp_dir: str | None = None


class BrandTemplateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    caption_font_name: str | None = Field(None, max_length=80)
    caption_font_size_pct: float | None = Field(None, gt=0, lt=0.5)
    caption_primary_color: str | None = Field(None, max_length=20)
    caption_secondary_color: str | None = Field(None, max_length=20)
    caption_outline_color: str | None = Field(None, max_length=20)
    caption_outline_width: int | None = Field(None, ge=0, le=20)
    caption_shadow_color: str | None = Field(None, max_length=20)
    caption_margin_v_pct: float | None = Field(None, ge=0, lt=1)
    hook_font_size_pct: float | None = Field(None, gt=0, lt=0.5)
    hook_box_alpha: float | None = Field(None, ge=0, le=1)


class BrandTemplatePatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    caption_font_name: str | None = Field(None, max_length=80)
    caption_font_size_pct: float | None = Field(None, gt=0, lt=0.5)
    caption_primary_color: str | None = Field(None, max_length=20)
    caption_secondary_color: str | None = Field(None, max_length=20)
    caption_outline_color: str | None = Field(None, max_length=20)
    caption_outline_width: int | None = Field(None, ge=0, le=20)
    caption_shadow_color: str | None = Field(None, max_length=20)
    caption_margin_v_pct: float | None = Field(None, ge=0, lt=1)
    hook_font_size_pct: float | None = Field(None, gt=0, lt=0.5)
    hook_box_alpha: float | None = Field(None, ge=0, le=1)


class CreateJobResponse(BaseModel):
    job_id: str
    status: str
    status_url: str
    events_url: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/jobs", response_model=CreateJobResponse, status_code=202)
def create_job(payload: CreateJobRequest, background_tasks: BackgroundTasks) -> CreateJobResponse:
    if payload.max_dur < payload.min_dur:
        raise HTTPException(status_code=422, detail="max_dur must be greater than or equal to min_dur")

    job_id = uuid4().hex
    settings = _model_to_dict(payload)
    settings["output_dir"] = payload.output_dir or f"output/jobs/{job_id}"
    settings["temp_dir"] = payload.temp_dir or f"temp/jobs/{job_id}"

    store.create_job(job_id, payload.source, settings)
    background_tasks.add_task(_run_job, job_id, settings)

    return CreateJobResponse(
        job_id=job_id,
        status="queued",
        status_url=f"/jobs/{job_id}",
        events_url=f"/jobs/{job_id}/events",
    )


@app.get("/jobs")
def list_jobs(limit: int = Query(50, ge=1, le=200)) -> dict[str, object]:
    jobs = store.list_jobs(limit=limit)
    return {"jobs": jobs}


@app.get("/jobs/{job_id}")
def get_job(
    job_id: str,
    sort: Literal["chrono", "score"] = "chrono",
) -> dict[str, object]:
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return {"job": job, "clips": store.get_clips(job_id, sort=sort)}


# ── Clip review (Phase 3) ──────────────────────────────────────────────────────

class ClipPatchRequest(BaseModel):
    title: str | None = Field(None, max_length=200)
    hook: str | None = Field(None, max_length=200)
    reason: str | None = Field(None, max_length=2000)
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, ge=0)
    virality_score: int | None = Field(None, ge=0, le=100)


class ClipReactionRequest(BaseModel):
    liked: bool | None  # True / False / null clears


@app.get("/clips/{clip_id}")
def get_clip(clip_id: int) -> dict[str, object]:
    clip = store.get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")
    return clip


@app.patch("/clips/{clip_id}")
def patch_clip(clip_id: int, payload: ClipPatchRequest) -> dict[str, object]:
    clip = store.get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")

    updates = _model_to_dict(payload)
    updates = {k: v for k, v in updates.items() if v is not None}
    if not updates:
        return clip

    new_start = updates.get("start", clip["start"])
    new_end = updates.get("end", clip["end"])
    if new_end <= new_start:
        raise HTTPException(status_code=422, detail="end must be greater than start")
    if "start" in updates or "end" in updates:
        updates["duration"] = round(new_end - new_start, 2)

    return store.update_clip(clip_id, **updates)


@app.post("/clips/{clip_id}/reaction")
def react_clip(clip_id: int, payload: ClipReactionRequest) -> dict[str, object]:
    clip = store.get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")
    return store.set_clip_reaction(clip_id, payload.liked)


# ── Brand templates (Phase 4) ──────────────────────────────────────────────────


@app.post("/brand-templates", status_code=201)
def create_template(payload: BrandTemplateRequest) -> dict[str, object]:
    fields = _model_to_dict(payload)
    fields = {k: v for k, v in fields.items() if v is not None}
    return store.create_template(**fields)


@app.get("/brand-templates")
def list_templates() -> dict[str, object]:
    return {"templates": store.list_templates()}


@app.get("/brand-templates/{template_id}")
def get_template(template_id: int) -> dict[str, object]:
    tpl = store.get_template(template_id)
    if tpl is None:
        raise HTTPException(status_code=404, detail="template not found")
    return tpl


@app.patch("/brand-templates/{template_id}")
def patch_template(template_id: int, payload: BrandTemplatePatch) -> dict[str, object]:
    if store.get_template(template_id) is None:
        raise HTTPException(status_code=404, detail="template not found")
    updates = _model_to_dict(payload)
    updates = {k: v for k, v in updates.items() if v is not None}
    return store.update_template(template_id, **updates)


@app.delete("/brand-templates/{template_id}", status_code=204)
def delete_template(template_id: int) -> None:
    if not store.delete_template(template_id):
        raise HTTPException(status_code=404, detail="template not found")


@app.get("/clips/{clip_id}/file")
def stream_clip_file(
    clip_id: int,
    kind: Literal["mp4", "srt"] = Query("mp4"),
):
    """Stream the rendered MP4 or SRT for a clip."""
    clip = store.get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")
    path = clip["clip_path"] if kind == "mp4" else clip["srt_path"]
    if not path:
        raise HTTPException(status_code=404, detail=f"{kind} not available")
    import os as _os
    if not _os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"{kind} file missing on disk")
    media = "video/mp4" if kind == "mp4" else "application/x-subrip"
    return FileResponse(path, media_type=media, filename=_os.path.basename(path))


@app.post("/clips/{clip_id}/rerender", status_code=202)
def rerender_clip(clip_id: int, background_tasks: BackgroundTasks) -> dict[str, object]:
    clip = store.get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")
    job = store.get_job(clip["job_id"])
    if job is None:
        raise HTTPException(status_code=409, detail="parent job missing")
    if not job.get("video_path"):
        raise HTTPException(
            status_code=409,
            detail="job context not persisted; rerun the parent job first",
        )

    background_tasks.add_task(_rerender_clip, clip_id)
    return {"clip_id": clip_id, "status": "queued"}


def _rerender_clip(clip_id: int) -> None:
    from pipeline.clip_renderer import render_clip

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

    # Hydrate the highlight dict from clip metadata so sub-scores/social fields survive
    persisted = clip.get("metadata") or {}
    highlight = {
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
    }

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
            reframe=str(clip.get("reframe") or settings.get("reframe", "face")),
            tracker=str(settings.get("tracker", "auto")),
            template=template,
            karaoke=bool(settings.get("karaoke", True)),
            hook_overlay=bool(settings.get("hook_overlay", True)),
            output_dir=str(settings.get("output_dir", "output")),
            temp_dir=str(settings.get("temp_dir", "temp")),
        )
    except Exception as exc:
        store.update_clip(clip_id, metadata_json=json.dumps({"error": str(exc)}))
        return

    store.update_clip(
        clip_id,
        clip_path=new_info["clip_path"],
        srt_path=new_info["srt_path"],
        duration=new_info["duration"],
        format=new_info["format"],
        reframe=new_info["reframe"],
        metadata_json=json.dumps(new_info, ensure_ascii=False),
    )


@app.get("/jobs/{job_id}/events")
async def stream_job_events(job_id: str) -> StreamingResponse:
    async def events():
        last_payload = None
        while True:
            job = store.get_job(job_id)
            if job is None:
                yield _sse({"error": "job not found"}, event="error")
                return

            payload = {
                "id": job["id"],
                "status": job["status"],
                "progress": job["progress"],
                "message": job["message"],
                "error": job.get("error"),
                "updated_at": job["updated_at"],
            }
            encoded = json.dumps(payload, ensure_ascii=False)
            if encoded != last_payload:
                yield _sse(payload)
                last_payload = encoded

            if job["status"] in TERMINAL_STATUSES:
                return
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream")


def _run_job(job_id: str, settings: dict[str, object]) -> None:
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
        result = run_pipeline_with_context(
            source=str(settings["source"]),
            num_clips=int(settings["num_clips"]),
            min_dur=int(settings["min_dur"]),
            max_dur=int(settings["max_dur"]),
            reframe=str(settings["reframe"]),
            tracker=str(settings.get("tracker", "auto")),
            karaoke=bool(settings["karaoke"]),
            hook_overlay=bool(settings["hook_overlay"]),
            template=template,
            output_dir=str(settings["output_dir"]),
            temp_dir=str(settings["temp_dir"]),
            user_prompt=settings.get("user_prompt"),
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


def _model_to_dict(model: BaseModel) -> dict[str, object]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def _sse(payload: dict[str, object], event: str | None = None) -> str:
    prefix = f"event: {event}\n" if event else ""
    return f"{prefix}data: {json.dumps(payload, ensure_ascii=False)}\n\n"
