"""Clip review, reaction, file streaming, and rerender endpoints."""
from __future__ import annotations

import os
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import FileResponse

from .. import workers
from ..schemas import ClipPatchRequest, ClipReactionRequest, model_to_dict
from ..store_singleton import get_store


router = APIRouter(tags=["clips"])


@router.get("/clips/{clip_id}")
def get_clip(clip_id: int) -> dict[str, object]:
    clip = get_store().get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")
    return clip


@router.patch("/clips/{clip_id}")
def patch_clip(clip_id: int, payload: ClipPatchRequest) -> dict[str, object]:
    clip = get_store().get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")

    updates = {k: v for k, v in model_to_dict(payload).items() if v is not None}
    if not updates:
        return clip

    new_start = updates.get("start", clip["start"])
    new_end = updates.get("end", clip["end"])
    if new_end <= new_start:
        raise HTTPException(status_code=422, detail="end must be greater than start")
    if "start" in updates or "end" in updates:
        updates["duration"] = round(new_end - new_start, 2)

    return get_store().update_clip(clip_id, **updates)


@router.post("/clips/{clip_id}/reaction")
def react_clip(clip_id: int, payload: ClipReactionRequest) -> dict[str, object]:
    if get_store().get_clip(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip not found")
    return get_store().set_clip_reaction(clip_id, payload.liked)


@router.get("/clips/{clip_id}/file")
def stream_clip_file(
    clip_id: int,
    kind: Literal["mp4", "srt", "thumb"] = Query("mp4"),
):
    """Stream the rendered MP4, SRT, or JPEG thumbnail for a clip."""
    clip = get_store().get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")
    path_by_kind = {
        "mp4": clip["clip_path"],
        "srt": clip["srt_path"],
        "thumb": clip.get("thumbnail_path", ""),
    }
    path = path_by_kind[kind]
    if not path:
        raise HTTPException(status_code=404, detail=f"{kind} not available")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"{kind} file missing on disk")
    media = {
        "mp4": "video/mp4",
        "srt": "application/x-subrip",
        "thumb": "image/jpeg",
    }[kind]
    return FileResponse(path, media_type=media, filename=os.path.basename(path))


@router.post("/clips/{clip_id}/rerender", status_code=202)
def rerender_clip(
    clip_id: int,
    background_tasks: BackgroundTasks,
) -> dict[str, object]:
    clip = get_store().get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="clip not found")
    job = get_store().get_job(clip["job_id"])
    if job is None:
        raise HTTPException(status_code=409, detail="parent job missing")
    if not job.get("video_path"):
        raise HTTPException(
            status_code=409,
            detail="job context not persisted; rerun the parent job first",
        )

    background_tasks.add_task(workers.rerender_clip, get_store(), clip_id)
    return {"clip_id": clip_id, "status": "queued"}
