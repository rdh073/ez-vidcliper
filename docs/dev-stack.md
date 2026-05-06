# Recommended Development Stack

This repo should evolve as a local-first OpusClip-like app, not jump straight into a multi-tenant SaaS. Keep the current Python pipeline as the core engine and add a thin product layer around it.

## Recommended Stack

| Layer | Recommended Choice | Why |
| --- | --- | --- |
| Video engine | Current Python `pipeline/` modules | Already working and tested |
| API | FastAPI | Simple upload/job APIs, typed request models, native async routes |
| Worker | Redis + RQ or ARQ | Enough for local-first long-running video jobs |
| Queue upgrade | Celery later | Use only when multi-node scaling, retries, and routing get more complex |
| Storage | SQLite first | Zero-ops local project/job history |
| Storage upgrade | PostgreSQL later | Needed for hosted users, teams, billing, and concurrent writers |
| Frontend | React + Vite + Tailwind | Faster dashboard iteration than Streamlit, easier clip cards/editor/timeline |
| Progress | WebSocket or SSE | Live job progress without polling every pipeline step |
| Files | Local `data/`, `temp/`, `output/` | Matches current repo and local-first positioning |
| Object storage | S3/R2 later | Needed only for hosted mode or remote workers |
| AI provider | Keep Gemini/Groq now | Avoid provider churn while product surface is missing |
| Provider abstraction | Add later | Useful when adding OpenRouter, local Whisper, or Claude/OpenAI alternatives |

## Target Architecture

```text
Browser dashboard
  -> FastAPI backend
  -> SQLite job/project database
  -> Redis queue
  -> Python worker
  -> existing pipeline modules
  -> local file storage
  -> progress stream back to browser
```

## Backend Shape

Suggested API endpoints:

| Endpoint | Purpose |
| --- | --- |
| `POST /jobs` | Submit a URL/local upload and pipeline settings |
| `GET /jobs` | List previous jobs |
| `GET /jobs/{id}` | Get job status, settings, source, and clips |
| `GET /jobs/{id}/events` | Stream progress by SSE or WebSocket |
| `POST /clips/{id}/rerender` | Re-render one clip after changing settings |
| `PATCH /clips/{id}` | Edit title, hook, start/end, or style metadata |
| `GET /clips/{id}/download` | Download MP4/SRT |

Suggested database tables:

| Table | Purpose |
| --- | --- |
| `jobs` | Source, status, progress, settings, errors, timestamps |
| `clips` | Clip timing, title, hook, score, reason, paths, render settings |
| `assets` | Optional logos, fonts, intro/outro, B-roll |
| `brand_templates` | Caption style, layout, overlay, and export defaults |
| `events` | Optional append-only job progress/debug log |

## Worker Responsibilities

The worker should own the long-running pipeline:

1. Download or validate source video.
2. Extract audio.
3. Transcribe segments and words.
4. Detect highlights.
5. Detect scene boundaries.
6. Track faces per clip.
7. Generate captions.
8. Render clips.
9. Persist metadata and final status.

Each step should publish progress as `{percent, stage, message}` so the frontend can show useful status.

## Why Not Keep Streamlit Long-Term

Streamlit is good for the current prototype, but it becomes awkward for an OpusClip-like editor because the product needs job history, realtime progress, clip previews, editing state, downloads, template forms, and eventually timeline interactions.

Keep Streamlit until the FastAPI backend is stable. Then move product UI to React and keep Streamlit only as a debug/demo entry point if useful.

## Near-Term Dependencies

Add only when implementing the backend:

```text
fastapi
uvicorn[standard]
pydantic
sqlmodel or sqlalchemy
redis
rq or arq
python-multipart
```

Avoid adding Postgres, Celery, auth, billing, and cloud storage until local jobs and clip editing are solid.

## Future AI/Video Upgrades

| Upgrade | Why |
| --- | --- |
| faster-whisper | Local/private transcription fallback |
| MediaPipe | Better face/person tracking than Haar cascade |
| YOLO | Better person/object tracking for multi-speaker or non-face scenes |
| Pyannote | Speaker diarization and active-speaker logic |
| Pexels API | Stock B-roll MVP |
| OpenRouter | Model choice without provider-specific code |
