from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from main import run_pipeline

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


class CreateJobRequest(BaseModel):
    source: str = Field(..., min_length=1, description="YouTube URL or local video path")
    num_clips: int = Field(5, ge=1, le=20)
    min_dur: int = Field(30, ge=5, le=600)
    max_dur: int = Field(90, ge=5, le=900)
    reframe: Literal["face", "blur", "center", "none"] = "face"
    karaoke: bool = True
    hook_overlay: bool = True
    output_dir: str | None = None
    temp_dir: str | None = None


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
def get_job(job_id: str) -> dict[str, object]:
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return {"job": job, "clips": store.get_clips(job_id)}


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

    try:
        clips = run_pipeline(
            source=str(settings["source"]),
            num_clips=int(settings["num_clips"]),
            min_dur=int(settings["min_dur"]),
            max_dur=int(settings["max_dur"]),
            reframe=str(settings["reframe"]),
            karaoke=bool(settings["karaoke"]),
            hook_overlay=bool(settings["hook_overlay"]),
            output_dir=str(settings["output_dir"]),
            temp_dir=str(settings["temp_dir"]),
            on_progress=progress_sink,
        )
    except Exception as exc:
        store.fail_job(job_id, str(exc))
        return

    store.complete_job(job_id, clips)


def _model_to_dict(model: BaseModel) -> dict[str, object]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def _sse(payload: dict[str, object], event: str | None = None) -> str:
    prefix = f"event: {event}\n" if event else ""
    return f"{prefix}data: {json.dumps(payload, ensure_ascii=False)}\n\n"
