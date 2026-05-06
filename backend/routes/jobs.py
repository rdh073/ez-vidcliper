"""Job submission, listing, detail, and SSE progress stream."""
from __future__ import annotations

import asyncio
import json
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import StreamingResponse

from .. import workers
from ..job_store import TERMINAL_STATUSES
from ..schemas import CreateJobRequest, CreateJobResponse, model_to_dict
from ..store_singleton import get_store


router = APIRouter(tags=["jobs"])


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


@router.get("/jobs/{job_id}/events")
async def stream_job_events(job_id: str) -> StreamingResponse:
    async def events():
        last_payload = None
        while True:
            job = get_store().get_job(job_id)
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


def _sse(payload: dict[str, object], event: str | None = None) -> str:
    prefix = f"event: {event}\n" if event else ""
    return f"{prefix}data: {json.dumps(payload, ensure_ascii=False)}\n\n"
