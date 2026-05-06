"""Job submission, listing, detail, and SSE progress stream."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import AsyncIterable, Literal
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.sse import EventSourceResponse, ServerSentEvent

from .. import workers
from ..job_store import TERMINAL_STATUSES
from ..schemas import CreateJobRequest, CreateJobResponse, model_to_dict
from ..store_singleton import get_store


router = APIRouter(tags=["jobs"])

# Cap source uploads. Anything bigger should be a YT URL or a path on disk.
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB
ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}


def _upload_dir() -> Path:
    """Where source uploads land. Override with ``CLIPER_UPLOAD_DIR``."""
    base = Path(os.environ.get("CLIPER_UPLOAD_DIR", "temp/uploads"))
    base.mkdir(parents=True, exist_ok=True)
    return base


@router.post("/jobs/upload", status_code=201)
async def upload_source(file: UploadFile = File(...)) -> dict[str, object]:
    """Multipart upload for source video files.

    Saves the file under ``temp/uploads/<uuid><ext>`` and returns the
    absolute path so the caller can drop it into the regular ``source``
    field of POST /jobs.

    Single-user / local-first: no auth, no quota. The ``MAX_UPLOAD_BYTES``
    cap is just there to fail fast on accidental drops of huge archives.
    """
    suffix = Path(file.filename or "video").suffix.lower()
    if suffix not in ALLOWED_VIDEO_EXTS:
        raise HTTPException(
            status_code=415,
            detail=(
                f"unsupported file type {suffix!r}. "
                f"Allowed: {sorted(ALLOWED_VIDEO_EXTS)}"
            ),
        )

    fname = f"{uuid4().hex[:12]}{suffix}"
    dest = _upload_dir() / fname

    # Stream-copy with size guard so we don't load the whole file into memory.
    bytes_written = 0
    with dest.open("wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            bytes_written += len(chunk)
            if bytes_written > MAX_UPLOAD_BYTES:
                out.close()
                try:
                    dest.unlink()
                except OSError:
                    pass
                raise HTTPException(
                    status_code=413,
                    detail=f"upload exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB cap",
                )
            out.write(chunk)

    return {
        "path": str(dest.resolve()),
        "filename": file.filename or fname,
        "size": bytes_written,
    }


@router.post("/jobs", response_model=CreateJobResponse, status_code=202)
def create_job(
    payload: CreateJobRequest,
    background_tasks: BackgroundTasks,
) -> CreateJobResponse:
    if payload.max_dur < payload.min_dur:
        raise HTTPException(
            status_code=422,
            detail="max_dur must be greater than or equal to min_dur",
        )

    job_id = uuid4().hex
    settings = model_to_dict(payload)
    settings["output_dir"] = payload.output_dir or f"output/jobs/{job_id}"
    settings["temp_dir"] = payload.temp_dir or f"temp/jobs/{job_id}"

    store = get_store()
    store.create_job(job_id, payload.source, settings)
    background_tasks.add_task(workers.run_job, store, job_id, settings)

    return CreateJobResponse(
        job_id=job_id,
        status="queued",
        status_url=f"/jobs/{job_id}",
        events_url=f"/jobs/{job_id}/events",
    )


@router.get("/jobs")
def list_jobs(limit: int = Query(50, ge=1, le=200)) -> dict[str, object]:
    return {"jobs": get_store().list_jobs(limit=limit)}


@router.get("/jobs/{job_id}")
def get_job(
    job_id: str,
    sort: Literal["chrono", "score"] = "chrono",
) -> dict[str, object]:
    job = get_store().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return {"job": job, "clips": get_store().get_clips(job_id, sort=sort)}


@router.get("/jobs/{job_id}/events", response_class=EventSourceResponse)
async def stream_job_events(
    job_id: str, request: Request,
) -> AsyncIterable[ServerSentEvent]:
    """Stream a job's status / progress as Server-Sent Events.

    EventSourceResponse handles the SSE wire format, keep-alive pings (every
    15s), Cache-Control: no-cache, and X-Accel-Buffering: no automatically —
    no need to hand-roll any of that here.

    The loop bails out the moment the client disconnects so we don't keep
    polling the store for a tab that's already closed.
    """
    last_payload: dict | None = None
    while True:
        if await request.is_disconnected():
            return

        job = get_store().get_job(job_id)
        if job is None:
            yield ServerSentEvent(data={"error": "job not found"}, event="error")
            return

        payload = {
            "id": job["id"],
            "status": job["status"],
            "progress": job["progress"],
            "message": job["message"],
            "error": job.get("error"),
            "updated_at": job["updated_at"],
        }
        if payload != last_payload:
            yield ServerSentEvent(data=payload)
            last_payload = payload

        if job["status"] in TERMINAL_STATUSES:
            return
        await asyncio.sleep(1)
