"""Tool specs for the agent runtime.

Each tool is a small spec dict the runtime adapter can register with
Pydantic AI (or any other framework that accepts JSON-schema-described
tools). Implementations call into the existing :class:`JobStore` — no
new business logic.

Keeping the specs declarative lets us swap runtimes without rewriting
tool plumbing.
"""
from __future__ import annotations

from typing import Any, Callable

from ..job_store import JobStore


def build_tool_specs(store: JobStore) -> list[dict[str, Any]]:
    """Return JSON-schema tool specs bound to a concrete JobStore."""
    return [
        {
            "name": "list_jobs",
            "description": "List recent VidCliper jobs with their status, source, and clip count.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}
                },
                "required": [],
            },
            "fn": _bind(store.list_jobs, lambda args: {"limit": int(args.get("limit", 20))}),
        },
        {
            "name": "get_job",
            "description": "Get a job's details — settings, status, progress, error, and clips.",
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string"},
                    "sort": {"type": "string", "enum": ["chrono", "score"], "default": "score"},
                },
                "required": ["job_id"],
            },
            "fn": _job_detail(store),
        },
        {
            "name": "get_clip",
            "description": "Fetch one clip by id — title, hook, scores, timing, paths, sub-scores, hashtags.",
            "parameters": {
                "type": "object",
                "properties": {"clip_id": {"type": "integer"}},
                "required": ["clip_id"],
            },
            "fn": _bind(store.get_clip, lambda args: {"clip_id": int(args["clip_id"])}),
        },
        {
            "name": "patch_clip",
            "description": (
                "Update a clip's editable fields. Use this to rename, rewrite the hook, "
                "or extend/shrink the start/end window. Duration is recomputed automatically."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "clip_id": {"type": "integer"},
                    "title": {"type": "string"},
                    "hook": {"type": "string"},
                    "reason": {"type": "string"},
                    "start": {"type": "number", "minimum": 0},
                    "end": {"type": "number", "minimum": 0},
                    "virality_score": {"type": "integer", "minimum": 0, "maximum": 100},
                },
                "required": ["clip_id"],
            },
            "fn": _patch_clip(store),
        },
        {
            "name": "set_clip_reaction",
            "description": "Like, dislike, or clear the reaction on a clip.",
            "parameters": {
                "type": "object",
                "properties": {
                    "clip_id": {"type": "integer"},
                    "liked": {"type": ["boolean", "null"]},
                },
                "required": ["clip_id"],
            },
            "fn": _bind(
                store.set_clip_reaction,
                lambda args: {"clip_id": int(args["clip_id"]), "liked": args.get("liked")},
            ),
        },
        {
            "name": "rerender_clip",
            "description": (
                "Schedule a single-clip re-render using the parent job's persisted "
                "context. Returns the queued job id; actual render happens asynchronously."
            ),
            "parameters": {
                "type": "object",
                "properties": {"clip_id": {"type": "integer"}},
                "required": ["clip_id"],
            },
            "fn": _rerender(store),
        },
    ]


# ── Adapters ──────────────────────────────────────────────────────────────────

def _bind(method: Callable, args_fn: Callable[[dict[str, Any]], dict[str, Any]]) -> Callable:
    def call(args: dict[str, Any]) -> Any:
        return method(**args_fn(args))
    return call


def _job_detail(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        job_id = str(args["job_id"])
        sort = str(args.get("sort", "score"))
        job = store.get_job(job_id)
        if job is None:
            return {"error": f"job not found: {job_id}"}
        return {"job": job, "clips": store.get_clips(job_id, sort=sort)}
    return call


def _patch_clip(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        clip_id = int(args.pop("clip_id"))
        clip = store.get_clip(clip_id)
        if clip is None:
            return {"error": f"clip not found: {clip_id}"}

        # Filter out None / unrecognized
        edits = {k: v for k, v in args.items() if v is not None}

        new_start = edits.get("start", clip["start"])
        new_end = edits.get("end", clip["end"])
        if new_end <= new_start:
            return {"error": "end must be greater than start"}
        if "start" in edits or "end" in edits:
            edits["duration"] = round(new_end - new_start, 2)

        return store.update_clip(clip_id, **edits) or {}
    return call


def _rerender(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        import threading
        from .. import workers  # local to avoid circular import at module load
        clip_id = int(args["clip_id"])
        clip = store.get_clip(clip_id)
        if clip is None:
            return {"error": f"clip not found: {clip_id}"}
        job = store.get_job(clip["job_id"])
        if job is None or not job.get("video_path"):
            return {"error": "parent job missing or context not persisted"}
        # Fire-and-forget — ffmpeg can run for tens of seconds; we don't want
        # to block the agent thread on it. The real route handler uses
        # FastAPI BackgroundTasks; tools don't have that context, so a daemon
        # thread is the simplest equivalent.
        threading.Thread(
            target=workers.rerender_clip,
            args=(store, clip_id),
            daemon=True,
        ).start()
        return {"clip_id": clip_id, "status": "queued"}
    return call
