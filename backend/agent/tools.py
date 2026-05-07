"""Tool registry for the agent runtime.

Every entry is a JSON-schema spec dict with a bound ``fn(args: dict) -> Any``.
The agent runtime reads ``parameters`` to teach the LLM, then invokes ``fn``
when the model emits a tool call.

The registry is split into three layers so the LLM can drive the dashboard
end-to-end without UI interaction:

  Read-only filesystem discovery
    list_video_files — metadata-only local video path discovery inside
    approved scan roots.
  Runtime capability discovery
    discover_job_capabilities — inspect non-secret transcriber / LLM defaults
    and recommend create_job provider overrides.
  Job lifecycle
    list_jobs, get_job, get_job_status, get_job_transcript, create_job
  Settings
    set_job_default_settings — approval-gated updates for non-secret
    CLIPER_TRANSCRIBER / CLIPER_LLM_PROVIDER / CLIPER_LLM_MODEL defaults.
  Clip operations
    list_clips, get_clip, patch_clip, set_clip_reaction, rerender_clip
  Brand templates / B-roll
    list_brand_templates, get_brand_template, create_brand_template,
    patch_brand_template, delete_brand_template, set_job_template,
    list_broll_assets, get_broll_asset, register_broll_asset,
    delete_broll_asset, search_pexels
  Prompt engineering
    refine_user_prompt — calls the configured LLM provider to upgrade the
    user's draft prompt into an OpusClip-quality brief.
  External video knowledge
    ytvid_ingest_video, ytvid_get_summary, ytvid_chat — public YTVid.Chat API
    helpers for summarizing or asking questions about a YouTube video.

The shape stays declarative on purpose: swapping orchestration runtimes does
not touch tool implementations.
"""
from __future__ import annotations

import os
import threading
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, TypeVar
from uuid import uuid4

from pydantic import BaseModel

from ..job_store import JobStore
from ..schemas import (
    BrandTemplatePatch,
    BrandTemplateRequest,
    BrollAssetRegister,
    CreateJobRequest,
)

ModelT = TypeVar("ModelT", bound=BaseModel)


# ── Pydantic → tool-schema adapter ────────────────────────────────────────────

def schema_from_model(
    model_cls: type[BaseModel],
    *,
    omit: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Derive a JSON-schema tool spec ``parameters`` block from a Pydantic model.

    Lets a single source of truth — the Pydantic request model — drive both
    HTTP route validation AND the agent's tool surface. Drops fields listed
    in ``omit`` from properties/required (typical use: hide internal-only
    fields the LLM shouldn't be choosing, like ``output_dir`` / ``temp_dir``).

    Pydantic's ``title`` keys add no value for an LLM and inflate the prompt;
    we strip them. Other annotations (description, enum, default, min/max)
    survive and the LLM uses them.
    """
    raw = model_cls.model_json_schema()
    props = {k: v for k, v in (raw.get("properties") or {}).items() if k not in omit}
    for spec in props.values():
        spec.pop("title", None)
    required = [r for r in (raw.get("required") or []) if r not in omit]
    return {
        "type": "object",
        "properties": props,
        "required": required,
    }


def _with_id_schema(
    schema: dict[str, Any],
    *,
    name: str,
    spec: dict[str, Any],
) -> dict[str, Any]:
    """Return a copy of a model-derived schema with a required id field."""
    props = dict(schema.get("properties") or {})
    props[name] = spec
    required = list(schema.get("required") or [])
    if name not in required:
        required.insert(0, name)
    return {"type": "object", "properties": props, "required": required}


def _validate_model(
    model_cls: type[ModelT],
    args: dict[str, Any],
    *,
    omit: tuple[str, ...] = (),
) -> tuple[ModelT | None, str | None]:
    try:
        payload = model_cls(**{
            key: value
            for key, value in args.items()
            if key not in omit and value is not None
        })
    except Exception as exc:  # pydantic.ValidationError
        return None, f"invalid arguments: {exc}"
    return payload, None


def _create_job_schema() -> dict[str, Any]:
    schema = schema_from_model(CreateJobRequest, omit=("output_dir", "temp_dir"))
    props = dict(schema["properties"])
    props["force_new"] = {
        "type": "boolean",
        "default": False,
        "description": (
            "Set true only when the user explicitly asks to run a duplicate job "
            "with identical settings."
        ),
    }
    return {"type": "object", "properties": props, "required": schema["required"]}


# ── Public entry point ────────────────────────────────────────────────────────

def build_tool_specs(store: JobStore) -> list[dict[str, Any]]:
    """Return JSON-schema tool specs bound to a concrete JobStore."""
    specs = [
        # ── Read-only filesystem discovery ───────────────────────────────────
        {
            "name": "list_video_files",
            "description": (
                "List local video files by path from approved scan roots. Use this "
                "when the user asks to find/list videos on disk before creating a "
                "job. This is read-only metadata discovery: it returns paths, names, "
                "sizes, extensions, and modified timestamps only; it never reads file "
                "contents, never accepts glob patterns, and never mutates the filesystem."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "root": {
                        "type": "string",
                        "description": (
                            "Optional directory to scan. It must resolve inside an "
                            "approved video scan root; omit to scan all approved roots."
                        ),
                    },
                    "recursive": {
                        "type": "boolean",
                        "default": True,
                        "description": "Whether to search nested directories under the approved root.",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 200,
                        "default": 50,
                        "description": "Maximum number of video file metadata records to return.",
                    },
                },
                "required": [],
            },
            "fn": _list_video_files(),
        },

        # ── Runtime capability discovery ────────────────────────────────────
        {
            "name": "discover_job_capabilities",
            "description": (
                "Discover the current non-secret VidCliper job stack: configured "
                "transcriber, LLM provider, LLM model, readiness, missing setting "
                "keys, and recommended create_job overrides. Use this before "
                "create_job when the user asks you to choose the best provider/model "
                "or asks what CLIPER_TRANSCRIBER, CLIPER_LLM_PROVIDER, or "
                "CLIPER_LLM_MODEL should be."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "prefer_local": {
                        "type": "boolean",
                        "default": True,
                        "description": (
                            "Whether to prefer local/no-token options when they are ready. "
                            "Set false only when the user explicitly prefers managed APIs."
                        ),
                    },
                },
                "required": [],
            },
            "fn": _discover_job_capabilities(),
        },

        # ── Jobs ──────────────────────────────────────────────────────────────
        {
            "name": "list_jobs",
            "description": (
                "List recent VidCliper jobs (newest first) with status, source, "
                "progress, and clip count. Use this to find a job_id when the user "
                "refers to 'my last job', 'the running job', etc."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                },
                "required": [],
            },
            "fn": _bind(store.list_jobs, lambda a: {"limit": int(a.get("limit", 20))}),
        },
        {
            "name": "get_job",
            "description": (
                "Get a single job's full details — settings, status, progress, "
                "error, persisted context, and its clips. Use this when the user "
                "asks for a complete job review or when both job settings and clip "
                "rows are needed for the next answer."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string"},
                    "sort": {
                        "type": "string", "enum": ["chrono", "score"], "default": "score",
                    },
                },
                "required": ["job_id"],
            },
            "fn": _job_detail(store),
        },
        {
            "name": "get_job_status",
            "description": (
                "Get lightweight status/progress for one job without returning clips. "
                "Use this to answer 'is it done?', 'what is running?', or to poll a "
                "queued/processing job."
            ),
            "parameters": {
                "type": "object",
                "properties": {"job_id": {"type": "string"}},
                "required": ["job_id"],
            },
            "fn": _job_status(store),
        },
        {
            "name": "get_job_transcript",
            "description": (
                "Return persisted transcript segments for a completed/running job. "
                "Use this when the user asks what was said, wants a transcript excerpt, "
                "or wants to choose clip windows from transcript text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 40},
                },
                "required": ["job_id"],
            },
            "fn": _job_transcript(store),
        },
        {
            "name": "create_job",
            "description": (
                "Submit a new clip-extraction job from chat. Use this when the user "
                "says 'make clips from <url>' / 'process this video' / 'cliperin video <url>'. "
                "Returns the new job_id; ask the user to follow progress in the Pipeline pane "
                "or call get_job(job_id) periodically. The LLM provider for highlight scoring "
                "should be chosen with discover_job_capabilities when the user asks for the "
                "best available stack or when CLIPER_LLM_PROVIDER / CLIPER_LLM_MODEL is unset."
            ),
            # Schema derived from the same Pydantic model the HTTP route
            # validates against — one source of truth. output_dir/temp_dir
            # are backend-managed; we omit them from the LLM's surface.
            "parameters": _create_job_schema(),
            "requires_approval": True,
            "fn": _create_job(store),
        },

        # ── Settings ─────────────────────────────────────────────────────────
        {
            "name": "set_job_default_settings",
            "description": (
                "Persist non-secret job default settings supplied by the user: "
                "CLIPER_TRANSCRIBER, CLIPER_LLM_PROVIDER, and CLIPER_LLM_MODEL. "
                "Use only when the user explicitly asks to set or clear these defaults. "
                "Do not use this for API keys or secrets; ask the user to use Settings "
                "for credentials instead. Returns redacted setting state and refreshed "
                "job capability recommendations."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patch": {
                        "type": "object",
                        "description": (
                            "Object with only CLIPER_TRANSCRIBER, CLIPER_LLM_PROVIDER, "
                            "and/or CLIPER_LLM_MODEL. String sets a value; null or empty "
                            "string clears it so backend defaults apply."
                        ),
                        "additionalProperties": {
                            "type": ["string", "null"],
                        },
                    },
                },
                "required": ["patch"],
            },
            "requires_approval": True,
            "fn": _set_job_default_settings(),
        },

        # ── External video knowledge ────────────────────────────────────────
        {
            "name": "ytvid_ingest_video",
            "description": (
                "Ingest and index a YouTube video in YTVid.Chat. Use this before "
                "ytvid_get_summary or ytvid_chat when the user asks to summarize, "
                "understand, or ask questions about a YouTube URL without creating "
                "a local VidCliper render job. The operation is idempotent and safe "
                "to repeat for the same URL."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "video_url": {
                        "type": "string",
                        "minLength": 1,
                        "description": "Full YouTube video URL to ingest in YTVid.Chat.",
                    },
                },
                "required": ["video_url"],
            },
            "requires_approval": True,
            "fn": _ytvid_ingest_video(),
        },
        {
            "name": "ytvid_get_summary",
            "description": (
                "Fetch a markdown AI summary for a video already ingested by "
                "YTVid.Chat. Use this after ytvid_ingest_video returns a video_id, "
                "or when the user provides a known YouTube video id and asks for "
                "a summary rather than a new clip-rendering job."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "video_id": {
                        "type": "string",
                        "minLength": 1,
                        "description": "YouTube video id returned by ytvid_ingest_video.",
                    },
                },
                "required": ["video_id"],
            },
            "result_policy": "final_answer",
            "fn": _ytvid_get_summary(),
        },
        {
            "name": "ytvid_chat",
            "description": (
                "Ask a question about a video already processed by YTVid.Chat. Use "
                "this when the user wants an answer grounded in a specific YouTube "
                "video, not when they want local clip generation. If the video was "
                "not ingested in this conversation, call ytvid_ingest_video first."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "video_id": {
                        "type": "string",
                        "minLength": 1,
                        "description": "YouTube video id returned by ytvid_ingest_video.",
                    },
                    "query": {
                        "type": "string",
                        "minLength": 1,
                        "description": "Question to ask about the processed video.",
                    },
                    "user_id": {
                        "type": "string",
                        "default": "cliper-agent",
                        "description": "Arbitrary YTVid.Chat user id. Omit unless continuity is needed.",
                    },
                    "chat_history": {
                        "type": "array",
                        "default": [],
                        "description": "Prior YTVid.Chat messages to include. Usually omit.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "role": {"type": "string", "enum": ["user", "bot"]},
                                "content": {"type": "string"},
                            },
                        },
                    },
                },
                "required": ["video_id", "query"],
            },
            "result_policy": "final_answer",
            "fn": _ytvid_chat(),
        },

        # ── Clips ─────────────────────────────────────────────────────────────
        {
            "name": "list_clips",
            "description": (
                "List persisted clips for one job, including timing, titles, hooks, "
                "scores, and render paths. Use this when the user asks what clips were "
                "generated, wants the best clip, or needs a clip_id for a follow-up edit. "
                "Do not use this for job-level status; use get_job_status instead."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string"},
                    "sort": {
                        "type": "string", "enum": ["chrono", "score"], "default": "score",
                    },
                },
                "required": ["job_id"],
            },
            "fn": _bind(
                store.get_clips,
                lambda a: {"job_id": str(a["job_id"]), "sort": str(a.get("sort", "score"))},
            ),
        },
        {
            "name": "get_clip",
            "description": (
                "Fetch one clip by id — title, hook, scores, timing, paths, "
                "sub-scores, hashtags, and metadata. Use this when the user references "
                "a specific clip_id or when a precise edit/rerender needs the current "
                "clip state first. Do not pass clip_index; look up the numeric clip id "
                "with list_clips if needed."
            ),
            "parameters": {
                "type": "object",
                "properties": {"clip_id": {"type": "integer"}},
                "required": ["clip_id"],
            },
            "fn": _bind(store.get_clip, lambda a: {"clip_id": int(a["clip_id"])}),
        },
        {
            "name": "patch_clip",
            "description": (
                "Update a clip's editable fields. Use this to rename, rewrite the hook, "
                "change the explanation, adjust score, or extend/shrink the start/end window. "
                "Use only after identifying the numeric clip_id and when the user explicitly "
                "wants the saved clip changed. Duration is recomputed automatically; invalid "
                "start/end windows return a structured error."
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
            "requires_approval": True,
            "fn": _patch_clip(store),
        },
        {
            "name": "set_clip_reaction",
            "description": (
                "Set lightweight user feedback on a clip: liked, disliked, or cleared. "
                "Use this only when the user explicitly rates a clip or asks to remove a "
                "previous reaction. Returns the updated clip row so the assistant can confirm "
                "the saved reaction."
            ),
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
                lambda a: {"clip_id": int(a["clip_id"]), "liked": a.get("liked")},
            ),
            "requires_approval": True,
        },
        {
            "name": "rerender_clip",
            "description": (
                "Schedule a single-clip re-render using the parent job's persisted "
                "context. Use this after patch_clip or when the user asks to export the "
                "same clip again with current job/template settings. Returns queued status; "
                "rendering runs asynchronously and progress should be checked later."
            ),
            "parameters": {
                "type": "object",
                "properties": {"clip_id": {"type": "integer"}},
                "required": ["clip_id"],
            },
            "fn": _rerender_clip(store),
            "requires_approval": True,
            # Only meaningful when the user is on a job — without job context
            # the agent has no way to know which clip the user means.
            "visible_when": lambda deps: deps.job_id is not None,
        },

        # ── Brand templates ───────────────────────────────────────────────────
        {
            "name": "list_brand_templates",
            "description": (
                "List saved brand/caption templates (name, fonts, colors, logo, CTA). "
                "Use the returned id with set_job_template or create_job(template_id=...)."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
            "fn": lambda _a: store.list_templates(),
        },
        {
            "name": "get_brand_template",
            "description": (
                "Fetch one saved brand template's full caption, logo, CTA, intro, and outro "
                "settings. Use this before explaining a template or before applying/editing "
                "a specific template id. Do not use this to list available templates; call "
                "list_brand_templates first."
            ),
            "parameters": {
                "type": "object",
                "properties": {"template_id": {"type": "integer"}},
                "required": ["template_id"],
            },
            "fn": _bind(store.get_template, lambda a: {"template_id": int(a["template_id"])}),
        },
        {
            "name": "create_brand_template",
            "description": (
                "Create a saved brand/caption template. Use this when the user asks "
                "to save a new style preset with fonts, caption colors, logo, CTA, "
                "intro, or outro settings."
            ),
            "parameters": schema_from_model(BrandTemplateRequest),
            "requires_approval": True,
            "fn": _create_brand_template(store),
        },
        {
            "name": "patch_brand_template",
            "description": (
                "Update fields on an existing brand template. Requires template_id. "
                "Only use when the user explicitly asks to change a saved template."
            ),
            "parameters": _with_id_schema(
                schema_from_model(BrandTemplatePatch),
                name="template_id",
                spec={"type": "integer"},
            ),
            "requires_approval": True,
            "fn": _patch_brand_template(store),
        },
        {
            "name": "delete_brand_template",
            "description": (
                "Delete a saved brand template by id. Only use when the user explicitly "
                "asks to delete/remove a template."
            ),
            "parameters": {
                "type": "object",
                "properties": {"template_id": {"type": "integer"}},
                "required": ["template_id"],
            },
            "requires_approval": True,
            "fn": _delete_brand_template(store),
        },
        {
            "name": "set_job_template",
            "description": (
                "Assign a brand template to an existing job. Future re-renders will "
                "use the template's caption + logo + CTA settings."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string"},
                    "template_id": {
                        "type": ["integer", "null"],
                        "description": "Pass null to clear the template.",
                    },
                },
                "required": ["job_id"],
            },
            "requires_approval": True,
            "fn": _set_job_template(store),
            # Hide unless the session is bound to a job — the agent could in
            # principle ask for a job_id, but exposing this on the form view
            # invites it to ask the user for arguments mid-chat. Better UX:
            # hidden until job context exists.
            "visible_when": lambda deps: deps.job_id is not None,
        },

        # ── B-roll ────────────────────────────────────────────────────────────
        {
            "name": "list_broll_assets",
            "description": (
                "List registered B-roll assets, including uploads, remote URLs, and Pexels "
                "picks. Use this when the user asks what supplemental visuals are available "
                "or before choosing an asset_id for a clip edit. Returns saved asset metadata, "
                "not a live web search."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
            "fn": lambda _a: store.list_broll_assets(),
        },
        {
            "name": "get_broll_asset",
            "description": (
                "Fetch one registered B-roll asset by numeric asset_id. Use this when the "
                "user references a specific B-roll item or before explaining/deleting that "
                "asset. Do not use this for Pexels discovery; use search_pexels for live search."
            ),
            "parameters": {
                "type": "object",
                "properties": {"asset_id": {"type": "integer"}},
                "required": ["asset_id"],
            },
            "fn": _get_broll_asset(store),
        },
        {
            "name": "register_broll_asset",
            "description": (
                "Register a B-roll asset by URL or existing local path. Use this after "
                "the user provides an asset URL/path, or after choosing a Pexels result. "
                "For file uploads, the dashboard upload UI is still required."
            ),
            "parameters": schema_from_model(BrollAssetRegister),
            "requires_approval": True,
            "fn": _register_broll_asset(store),
        },
        {
            "name": "delete_broll_asset",
            "description": (
                "Delete a registered B-roll asset by id. If it is an uploaded file, the "
                "backend also removes the owned file from disk best-effort. Only use "
                "when the user explicitly asks to delete/remove an asset."
            ),
            "parameters": {
                "type": "object",
                "properties": {"asset_id": {"type": "integer"}},
                "required": ["asset_id"],
            },
            "requires_approval": True,
            "fn": _delete_broll_asset(store),
        },
        {
            "name": "search_pexels",
            "description": (
                "Proxy to the Pexels Videos API for B-roll candidates. Requires "
                "PEXELS_API_KEY in the environment. Returns lightweight result dicts; "
                "pick one and register it via the dashboard or list_broll_assets/create."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 1, "maxLength": 120},
                    "per_page": {"type": "integer", "minimum": 1, "maximum": 24, "default": 8},
                    "orientation": {
                        "type": "string", "enum": ["portrait", "landscape", "square"],
                    },
                },
                "required": ["query"],
            },
            "fn": _search_pexels(),
        },

        # ── Prompt engineering ────────────────────────────────────────────────
        {
            "name": "refine_user_prompt",
            "description": (
                "Take the user's rough creative brief for a clip job and return a "
                "tightened, more directive version that scores better with the highlight "
                "detector. Returns {refined, bullets, reasoning}. Keep the user's intent — "
                "don't invent constraints they didn't ask for. Use this before create_job "
                "when the user hasn't already given a polished prompt."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "draft": {
                        "type": "string", "minLength": 1, "maxLength": 4000,
                        "description": "The user's rough prompt.",
                    },
                    "audience": {
                        "type": "string", "maxLength": 240,
                        "description": "Optional: target audience or platform (e.g. 'TikTok founders').",
                    },
                    "vibe": {
                        "type": "string", "maxLength": 240,
                        "description": "Optional: tone/vibe (e.g. 'punchy', 'educational', 'controversial').",
                    },
                    "language": {
                        "type": "string", "maxLength": 40, "default": "en",
                        "description": "BCP-47 hint for output language. The detector itself is bilingual.",
                    },
                },
                "required": ["draft"],
            },
            "fn": _refine_user_prompt(),
        },
    ]
    return [_polish_tool_spec(spec) for spec in specs]


_PARAMETER_DESCRIPTION_DEFAULTS = {
    # Shared identifiers and pagination
    "job_id": "Stable job id returned by create_job, list_jobs, or get_job. Do not invent this value.",
    "clip_id": "Numeric clip id returned by list_clips, get_clip, or get_job. Do not use clip_index here.",
    "asset_id": "Numeric B-roll asset id returned by list_broll_assets or register_broll_asset.",
    "limit": "Maximum number of records to return. Use a small value unless the user asks for a full list.",
    "offset": "Zero-based transcript segment offset for paging through long transcripts.",
    "sort": "Clip ordering. Use score for best-first review, or chrono for source timeline order.",

    # Job creation
    "source": "YouTube URL or local video path to process into clips.",
    "num_clips": "Target number of clips to generate from the source video.",
    "min_dur": "Minimum clip duration in seconds. Must be lower than or equal to max_dur.",
    "max_dur": "Maximum clip duration in seconds. Must be greater than or equal to min_dur.",
    "reframe": "Video reframing strategy for rendered clips.",
    "aspect_ratio": "Output aspect ratio for rendered clips.",
    "tracker": "Face/object tracking implementation to use for reframing.",
    "karaoke": "Whether to render word-highlight karaoke captions.",
    "hook_overlay": "Whether to render a hook text overlay at the start of each clip.",
    "user_prompt": "Natural-language highlight selection brief. Describe moments to find, not render effects.",
    "template_id": "Numeric brand template id to apply, or null where supported to clear it.",
    "transcriber": "Optional transcription provider override. Omit to use the backend default.",
    "llm_provider": "Optional highlight-scoring LLM provider override. Omit to use the backend default.",
    "llm_model": "Optional model id override for the selected LLM provider.",
    "force_new": "Set true only when the user explicitly wants a duplicate job with identical settings.",

    # Clip edits
    "title": "New human-readable clip title.",
    "hook": "Short on-screen hook overlay text for the clip.",
    "reason": "Short explanation for why this clip is valuable or why the edit is being made.",
    "start": "Absolute start time in seconds from the source video. Must be less than end.",
    "end": "Absolute end time in seconds from the source video. Must be greater than start.",
    "virality_score": "Manual 0-100 score used for ranking clips.",
    "liked": "true to like, false to dislike, or null to clear the clip reaction.",

    # Brand templates
    "name": "User-facing name for the saved template or asset.",
    "caption_font_name": "Caption font family name to use when rendering subtitles.",
    "caption_font_size_pct": "Caption font size as a fraction of output video height.",
    "caption_primary_color": "Primary ASS/SSA caption color value.",
    "caption_secondary_color": "Secondary ASS/SSA caption color value for highlighted words.",
    "caption_outline_color": "ASS/SSA outline color value for caption stroke.",
    "caption_outline_width": "Caption outline/stroke width in pixels.",
    "caption_shadow_color": "ASS/SSA shadow color value for captions.",
    "caption_margin_v_pct": "Vertical caption margin as a fraction of output video height.",
    "hook_font_size_pct": "Hook overlay font size as a fraction of output video height.",
    "hook_box_alpha": "Hook background opacity from 0 to 1.",
    "logo_path": "Local path to a logo image. Empty string disables the logo.",
    "logo_position": "Logo placement corner on the output video.",
    "logo_scale_pct": "Logo width as a fraction of output width.",
    "logo_opacity": "Logo opacity from 0 to 1.",
    "cta_text": "Short call-to-action text shown near the end of the clip.",
    "cta_duration_s": "How many seconds the CTA remains visible at the end of the clip.",
    "intro_path": "Local path to an intro video/image asset. Empty string disables the intro.",
    "outro_path": "Local path to an outro video/image asset. Empty string disables the outro.",

    # B-roll and search
    "source_type": "Where the B-roll asset came from: upload, url, or pexels.",
    "source_path": "Existing local file path for an uploaded or local B-roll asset.",
    "source_url": "Remote URL for a URL or Pexels B-roll asset.",
    "duration": "Asset duration in seconds, if known.",
    "width": "Asset pixel width, if known.",
    "height": "Asset pixel height, if known.",
    "keywords": "Comma-separated search or classification terms for the asset.",
    "query": "Search phrase for finding B-roll videos.",
    "per_page": "Number of Pexels results to return.",
    "orientation": "Desired video orientation for B-roll search results.",

    # Prompt refinement
    "draft": "The user's rough creative brief to improve before creating a job.",
    "audience": "Optional target audience or platform framing.",
    "vibe": "Optional tone or editorial style to preserve in the refined brief.",
    "language": "BCP-47 language hint for the refined output.",
}


def _polish_tool_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Fill schema descriptions so the registry is useful to both LLMs and humans."""
    parameters = spec.get("parameters")
    if not isinstance(parameters, dict):
        return spec
    props = parameters.get("properties") or {}
    for name, prop in props.items():
        if not isinstance(prop, dict) or prop.get("description"):
            continue
        description = _PARAMETER_DESCRIPTION_DEFAULTS.get(name)
        if description:
            prop["description"] = description
    return spec


# ── Job-stack capability tool adapters ───────────────────────────────────────

def _discover_job_capabilities() -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        from ..job_capabilities import discover_job_capabilities
        return discover_job_capabilities(prefer_local=bool(args.get("prefer_local", True)))
    return call


def _set_job_default_settings() -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        from ..job_capabilities import apply_job_default_settings
        return apply_job_default_settings(args.get("patch"))
    return call


# ── Adapters ──────────────────────────────────────────────────────────────────

def _bind(method: Callable, args_fn: Callable[[dict[str, Any]], dict[str, Any]]) -> Callable:
    def call(args: dict[str, Any]) -> Any:
        return method(**args_fn(args))
    return call


_VIDEO_FILE_EXTENSIONS = {
    ".3g2", ".3gp", ".avi", ".flv", ".m2ts", ".m4v", ".mkv", ".mov",
    ".mp4", ".mpeg", ".mpg", ".mts", ".ts", ".webm", ".wmv",
}

_SKIPPED_SCAN_DIRS = {
    ".cache", ".git", ".hg", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".svn", ".venv", "__pycache__", "node_modules", "venv",
}


def _list_video_files() -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        limit = min(200, max(1, int(args.get("limit", 50))))
        recursive = bool(args.get("recursive", True))
        allowed_roots = _video_scan_roots()
        if not allowed_roots:
            return {
                "error": (
                    "no approved video scan roots are available; set "
                    "CLIPER_VIDEO_SCAN_ROOTS to one or more directories"
                ),
                "videos": [],
                "roots": [],
            }

        requested_root = str(args.get("root") or "").strip()
        if requested_root:
            target, error = _resolve_video_scan_root(requested_root, allowed_roots)
            if error:
                return {"error": error, "videos": [], "roots": []}
            scan_roots = [target]
        else:
            scan_roots = allowed_roots

        videos: list[dict[str, Any]] = []
        errors: list[str] = []
        truncated = False
        for root in scan_roots:
            for video in _iter_video_paths(root, recursive=recursive, errors=errors):
                row = _video_file_row(video)
                if row is None:
                    continue
                videos.append(row)
                if len(videos) >= limit:
                    truncated = True
                    break
            if truncated:
                break

        return {
            "roots": [str(p) for p in scan_roots],
            "videos": videos,
            "count": len(videos),
            "limit": limit,
            "truncated": truncated,
            "errors": errors[:20],
            "security": {
                "read_only": True,
                "contents_read": False,
                "glob_patterns_accepted": False,
                "follow_symlinks": False,
            },
        }
    return call


def _video_scan_roots() -> list[Path]:
    raw = os.environ.get("CLIPER_VIDEO_SCAN_ROOTS", "").strip()
    if raw:
        candidates = [Path(item).expanduser() for item in raw.split(os.pathsep) if item.strip()]
    else:
        cwd = Path.cwd()
        candidates = [
            cwd / "output",
            cwd / "temp",
            cwd / "data",
        ]

    roots: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        try:
            if candidate.is_symlink():
                continue
            resolved = candidate.resolve()
        except OSError:
            continue
        if not resolved.is_dir() or resolved.is_symlink():
            continue
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        roots.append(resolved)
    return roots


def _resolve_video_scan_root(raw_root: str, allowed_roots: list[Path]) -> tuple[Path | None, str | None]:
    raw_path = Path(raw_root).expanduser()
    try:
        if raw_path.is_symlink():
            return None, "root must not be a symlink"
        target = raw_path.resolve()
    except OSError as exc:
        return None, f"cannot resolve root: {exc}"

    if not target.exists():
        return None, f"root does not exist: {raw_root}"
    if not target.is_dir():
        return None, f"root is not a directory: {raw_root}"
    if target.is_symlink():
        return None, "root must not be a symlink"

    if not any(target == allowed or allowed in target.parents for allowed in allowed_roots):
        return None, "root is outside approved video scan roots"
    return target, None


def _iter_video_paths(root: Path, *, recursive: bool, errors: list[str]):
    if recursive:
        def on_error(exc: OSError) -> None:
            if len(errors) < 20:
                errors.append(f"{exc.filename or root}: {exc.strerror or exc}")

        for dirpath, dirnames, filenames in os.walk(root, topdown=True, onerror=on_error, followlinks=False):
            dirnames[:] = [
                name for name in dirnames
                if name not in _SKIPPED_SCAN_DIRS
                and not name.startswith(".")
                and not (Path(dirpath) / name).is_symlink()
            ]
            for filename in sorted(filenames):
                if filename.startswith("."):
                    continue
                path = Path(dirpath) / filename
                if _is_video_path(path):
                    yield path
        return

    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        errors.append(f"{root}: {exc.strerror or exc}")
        return
    for path in entries:
        if path.name.startswith("."):
            continue
        if _is_video_path(path):
            yield path


def _is_video_path(path: Path) -> bool:
    if path.suffix.lower() not in _VIDEO_FILE_EXTENSIONS:
        return False
    if path.is_symlink():
        return False
    try:
        return path.is_file()
    except OSError:
        return False


def _video_file_row(path: Path) -> dict[str, Any] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
    return {
        "path": str(path),
        "name": path.name,
        "extension": path.suffix.lower(),
        "size_bytes": stat.st_size,
        "modified_at": modified.isoformat().replace("+00:00", "Z"),
    }


def _job_detail(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        job_id = str(args["job_id"])
        sort = str(args.get("sort", "score"))
        job = store.get_job(job_id)
        if job is None:
            return {"error": f"job not found: {job_id}"}
        return {"job": job, "clips": store.get_clips(job_id, sort=sort)}
    return call


def _job_status(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        job_id = str(args["job_id"])
        job = store.get_job(job_id)
        if job is None:
            return {"error": f"job not found: {job_id}"}
        return {
            "id": job["id"],
            "status": job["status"],
            "progress": job["progress"],
            "message": job["message"],
            "error": job.get("error"),
            "clip_count": len(store.get_clips(job_id)),
            "created_at": job["created_at"],
            "updated_at": job["updated_at"],
            "completed_at": job.get("completed_at"),
        }
    return call


def _job_transcript(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        job_id = str(args["job_id"])
        try:
            transcript = store.get_job_transcript(job_id)
        except ValueError as exc:
            return {"error": str(exc)}
        if transcript is None:
            return {"error": f"job not found: {job_id}"}

        segments = list(transcript.get("segments") or [])
        offset = max(0, int(args.get("offset", 0)))
        limit = min(200, max(1, int(args.get("limit", 40))))
        page = segments[offset:offset + limit]
        result = {
            "job_id": job_id,
            "segments": page,
            "offset": offset,
            "limit": limit,
            "total_segments": len(segments),
            "has_more": offset + limit < len(segments),
        }
        if not segments:
            result["message"] = "transcript not persisted yet"
        return result
    return call


def _patch_clip(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        clip_id = int(args.pop("clip_id"))
        if store.get_clip(clip_id) is None:
            return {"error": f"clip not found: {clip_id}"}

        edits = {k: v for k, v in args.items() if v is not None}
        # Store enforces start<end + recomputes duration; surface its message.
        try:
            return store.update_clip(clip_id, **edits) or {}
        except ValueError as exc:
            return {"error": str(exc)}
    return call


def _rerender_clip(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        from .. import workers  # local to avoid import cycle at module load
        clip_id = int(args["clip_id"])
        clip = store.get_clip(clip_id)
        if clip is None:
            return {"error": f"clip not found: {clip_id}"}
        job = store.get_job(clip["job_id"])
        if job is None or not job.get("video_path"):
            return {"error": "parent job missing or context not persisted"}
        threading.Thread(
            target=workers.rerender_clip,
            args=(store, clip_id),
            daemon=True,
        ).start()
        return {"clip_id": clip_id, "status": "queued"}
    return call


def _create_job(store: JobStore) -> Callable:
    """Submit a new job. Mirrors POST /jobs but skips Pydantic validation —
    the JSON schema in the tool spec already constrains the inputs.

    A daemon thread runs the pipeline so we don't block the agent stream. The
    real route uses FastAPI BackgroundTasks; tools don't have that handle, so
    a background thread is the equivalent.
    """
    def call(args: dict[str, Any]) -> dict[str, Any]:
        from .. import workers  # local — avoid circular import with worker/store

        force_new = bool(args.get("force_new"))
        payload_args = {
            k: v for k, v in args.items()
            if k != "force_new" and v is not None
        }

        # Normalize through Pydantic to enforce ranges + defaults.
        payload, error = _validate_model(CreateJobRequest, payload_args)
        if error:
            return {"error": error}
        assert payload is not None

        normalized = payload.model_dump(exclude={"output_dir", "temp_dir"})
        idempotency_key = _stable_tool_key("create_job", normalized)
        if not force_new:
            existing = store.find_job_by_setting("_agent_idempotency_key", idempotency_key)
            if existing is not None:
                return {
                    "job_id": existing["id"],
                    "status": existing["status"],
                    "status_url": f"/jobs/{existing['id']}",
                    "events_url": f"/jobs/{existing['id']}/events",
                    "settings": existing["settings"],
                    "idempotent_replay": True,
                }

        job_id = uuid4().hex
        settings = payload.model_dump()
        settings["output_dir"] = payload.output_dir or f"output/jobs/{job_id}"
        settings["temp_dir"] = payload.temp_dir or f"temp/jobs/{job_id}"
        settings["_agent_idempotency_key"] = idempotency_key
        store.create_job(job_id, payload.source, settings)

        threading.Thread(
            target=workers.run_job,
            args=(store, job_id, settings),
            daemon=True,
        ).start()

        return {
            "job_id": job_id,
            "status": "queued",
            "status_url": f"/jobs/{job_id}",
            "events_url": f"/jobs/{job_id}/events",
            "settings": settings,
        }
    return call


def _ytvid_ingest_video() -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        from .ytvid_chat import ingest_video

        video_url = str(args.get("video_url") or "").strip()
        if not video_url:
            return {"error": "video_url is required"}
        try:
            return ingest_video(video_url)
        except Exception as exc:  # noqa: BLE001
            return {"error": f"ytvid ingest failed: {exc}"}
    return call


def _ytvid_get_summary() -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        from .ytvid_chat import get_summary

        video_id = str(args.get("video_id") or "").strip()
        if not video_id:
            return {"error": "video_id is required"}
        try:
            return get_summary(video_id)
        except Exception as exc:  # noqa: BLE001
            return {"error": f"ytvid summary failed: {exc}"}
    return call


def _ytvid_chat() -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        from .ytvid_chat import chat_with_video

        video_id = str(args.get("video_id") or "").strip()
        query = str(args.get("query") or "").strip()
        if not video_id:
            return {"error": "video_id is required"}
        if not query:
            return {"error": "query is required"}

        chat_history, error = _normalize_ytvid_chat_history(args.get("chat_history"))
        if error:
            return {"error": error}

        user_id = str(args.get("user_id") or "cliper-agent").strip() or "cliper-agent"
        try:
            return chat_with_video(
                video_id=video_id,
                user_id=user_id,
                query=query,
                chat_history=chat_history,
            )
        except Exception as exc:  # noqa: BLE001
            return {"error": f"ytvid chat failed: {exc}"}
    return call


def _normalize_ytvid_chat_history(value: Any) -> tuple[list[dict[str, str]], str | None]:
    if value is None:
        return [], None
    if not isinstance(value, list):
        return [], "chat_history must be a list"

    history: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            return [], "chat_history items must be objects"
        role = str(item.get("role") or "").strip()
        content = str(item.get("content") or "").strip()
        if role not in {"user", "bot"}:
            return [], "chat_history role must be 'user' or 'bot'"
        if not content:
            return [], "chat_history content is required"
        history.append({"role": role, "content": content})
    return history, None


def _set_job_template(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        job_id = str(args["job_id"])
        template_id = args.get("template_id")
        job = store.get_job(job_id)
        if job is None:
            return {"error": f"job not found: {job_id}"}

        if template_id is not None:
            tpl = store.get_template(int(template_id))
            if tpl is None:
                return {"error": f"template not found: {template_id}"}

        settings = dict(job.get("settings") or {})
        settings["template_id"] = (
            None if template_id is None else int(template_id)
        )
        store.update_job_settings(job_id, template_id=settings["template_id"])
        return {"job_id": job_id, "template_id": settings["template_id"]}
    return call


def _create_brand_template(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        payload, error = _validate_model(BrandTemplateRequest, args)
        if error:
            return {"error": error}
        assert payload is not None

        try:
            return store.create_template(**payload.model_dump(exclude_none=True))
        except ValueError as exc:
            return {"error": str(exc)}
    return call


def _patch_brand_template(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        template_id = int(args["template_id"])
        if store.get_template(template_id) is None:
            return {"error": f"template not found: {template_id}"}

        raw_updates = {
            key: value
            for key, value in args.items()
            if key != "template_id" and value is not None
        }
        payload, error = _validate_model(BrandTemplatePatch, raw_updates)
        if error:
            return {"error": error}
        assert payload is not None

        return store.update_template(template_id, **payload.model_dump(exclude_none=True)) or {}
    return call


def _delete_brand_template(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        template_id = int(args["template_id"])
        if not store.delete_template(template_id):
            return {"error": f"template not found: {template_id}"}
        return {"template_id": template_id, "deleted": True}
    return call


def _register_broll_asset(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        payload, error = _validate_model(BrollAssetRegister, args)
        if error:
            return {"error": error}
        assert payload is not None

        fields = payload.model_dump(exclude_none=True)
        if not fields.get("source_url") and not fields.get("source_path"):
            return {"error": "register requires source_url or source_path"}

        try:
            return store.create_broll_asset(**fields)
        except ValueError as exc:
            return {"error": str(exc)}
    return call


def _get_broll_asset(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        asset_id = int(args["asset_id"])
        asset = store.get_broll_asset(asset_id)
        if asset is None:
            return {"error": f"broll asset not found: {asset_id}"}
        return asset
    return call


def _delete_broll_asset(store: JobStore) -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        import os

        asset_id = int(args["asset_id"])
        asset = store.get_broll_asset(asset_id)
        if asset is None:
            return {"error": f"broll asset not found: {asset_id}"}
        if not store.delete_broll_asset(asset_id):
            return {"error": f"broll asset not found: {asset_id}"}

        removed_file = False
        if asset.get("source_type") == "upload" and asset.get("source_path"):
            try:
                os.remove(str(asset["source_path"]))
                removed_file = True
            except OSError:
                removed_file = False
        return {"asset_id": asset_id, "deleted": True, "removed_file": removed_file}
    return call


def _search_pexels() -> Callable:
    def call(args: dict[str, Any]) -> dict[str, Any]:
        from pipeline.broll_search import search_pexels_videos

        try:
            results = search_pexels_videos(
                str(args["query"]),
                per_page=int(args.get("per_page", 8)),
                orientation=args.get("orientation"),
            )
        except RuntimeError as exc:
            return {"error": str(exc)}
        return {"query": args["query"], "results": results}
    return call


def _refine_user_prompt() -> Callable:
    """Use the configured highlight LLM to upgrade a user's draft.

    We deliberately reuse the highlight-detector provider registry (Gemini
    default, override with CLIPER_LLM_PROVIDER) so the user pays in the same
    tier they're already paying for highlight scoring.
    """
    def call(args: dict[str, Any]) -> dict[str, Any]:
        import json
        import os
        from pipeline.llm_providers import get_provider

        draft = str(args["draft"]).strip()
        if not draft:
            return {"error": "draft is empty"}

        audience = str(args.get("audience") or "").strip()
        vibe = str(args.get("vibe") or "").strip()
        language = str(args.get("language") or "en").strip() or "en"

        system_prompt = _PROMPT_ENGINEER_SYSTEM.format(
            language=language,
            audience=audience or "(unspecified — pick a sensible default)",
            vibe=vibe or "(unspecified — match the draft's energy)",
            draft=draft,
        )

        provider_name = (
            os.environ.get("CLIPER_PROMPT_REFINER_PROVIDER")
            or os.environ.get("CLIPER_LLM_PROVIDER")
        )
        model_id = (
            os.environ.get("CLIPER_PROMPT_REFINER_MODEL")
            or os.environ.get("CLIPER_LLM_MODEL")
        )

        try:
            provider = get_provider(provider_name)
        except Exception as exc:  # noqa: BLE001 — surface upstream config errors
            return {"error": f"prompt-refiner provider unavailable: {exc}"}

        try:
            raw = provider(system_prompt, model_id)
        except Exception as exc:  # noqa: BLE001
            return {"error": f"refine call failed: {exc}"}

        return _parse_refined_prompt(raw, draft)
    return call


_PROMPT_ENGINEER_SYSTEM = (
    "You are a senior viral-clip editor. Rewrite the user's draft brief so "
    "VidCliper's highlight detector picks better clips.\n"
    "\n"
    "Hard rules:\n"
    "  - Stay faithful to the user's intent. Do NOT invent constraints they "
    "didn't ask for.\n"
    "  - Keep it under 6 sentences. Concrete > vague.\n"
    "  - Output language: {language}.\n"
    "  - Mention the desired audience and vibe ONLY if they fit naturally.\n"
    "  - Return STRICT JSON, no prose, no markdown fences.\n"
    "\n"
    "Schema: {{\"refined\": string, \"bullets\": string[], \"reasoning\": string}}\n"
    "  refined  — the upgraded prompt the user should paste into VidCliper.\n"
    "  bullets  — 3 to 5 bullet phrases the detector should look for "
    "(hook lines, emotion, payoff moments).\n"
    "  reasoning — one short paragraph (≤ 240 chars) explaining what you "
    "changed and why.\n"
    "\n"
    "Inputs:\n"
    "  audience: {audience}\n"
    "  vibe:     {vibe}\n"
    "  draft:    \"\"\"{draft}\"\"\"\n"
)


def _parse_refined_prompt(raw: str, draft: str) -> dict[str, Any]:
    """Best-effort extraction of the JSON object the model is asked to return.

    Falls back to {refined: <raw text>} so the agent can still ship something
    useful to the user even if the model chatted instead of producing JSON.
    """
    import json
    import re

    text = (raw or "").strip()
    # Strip ```json ... ``` fencing if the model added it.
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()

    # Locate the first balanced { ... } block.
    if not text.startswith("{"):
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            text = match.group(0)

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {
            "refined": text or draft,
            "bullets": [],
            "reasoning": "Model did not return valid JSON; passing raw text through.",
            "raw": raw,
        }

    if not isinstance(parsed, dict):
        return {
            "refined": str(parsed),
            "bullets": [],
            "reasoning": "Model returned non-object JSON; coerced to string.",
            "raw": raw,
        }

    refined = str(parsed.get("refined") or draft).strip()
    bullets = parsed.get("bullets") or []
    if not isinstance(bullets, list):
        bullets = [str(bullets)]
    bullets = [str(b).strip() for b in bullets if str(b).strip()]
    reasoning = str(parsed.get("reasoning") or "").strip()

    return {
        "refined": refined,
        "bullets": bullets[:5],
        "reasoning": reasoning,
    }


def _stable_tool_key(tool_name: str, payload: dict[str, Any]) -> str:
    encoded = _json_dumps_sorted({"tool": tool_name, "payload": payload})
    return sha256(encoded.encode("utf-8")).hexdigest()


def _json_dumps_sorted(value: Any) -> str:
    import json
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
