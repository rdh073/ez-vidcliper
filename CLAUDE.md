# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Does

VidCliper AI is an OpusClip-style auto-clipper. It extracts short highlight clips from long-form videos (YouTube URLs or local files), reframes them for vertical (face-tracked smart crop), burns OpusClip-style word-pop karaoke captions, and overlays an AI-generated hook on the first 2.5s.

Pipeline: download → extract audio → transcribe word-level (Groq Whisper) → score+rank highlights with hook (Gemini) → snap to scene boundaries → face-track → render with reframe+karaoke+hook (ffmpeg).

Output per run: numbered MP4s sorted by virality score, matching `.srt` files, and `clips_metadata.json` (includes `virality_score`, `hook`, `reframe`).

## Setup

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in GROQ_API_KEY and GEMINI_API_KEY
```

Requires `ffmpeg` and `ffprobe` installed system-wide.

## Running

**Modern dashboard (FastAPI + React):**
```bash
# backend
uvicorn backend.api:app --reload
# frontend (in another shell)
cd frontend && npm install && npm run dev
```
The dashboard is a 3-pane layout: PipelineSidebar (left) | Workspace (center) |
Inspector or Agent (right, toggle via ⌘K). State lives in a Zustand store
(`frontend/src/store/useAppStore.ts`); the agent panel has its own state
machine (`frontend/src/hooks/useAgent.ts`).

**Streamlit (legacy prototype):**
```bash
streamlit run app.py
```

**CLI:**
```bash
python main.py <youtube-url-or-local-file> \
    [--clips 5] [--min-dur 30] [--max-dur 90] \
    [--reframe face|blur|center|none] \
    [--no-karaoke] [--no-hook] [--output output/]
```

Default reframe is `face` (face-tracked 9:16 smart crop). Karaoke + hook overlay are on by default.

## Architecture

Three entry surfaces share the same `pipeline/` modules: CLI (`main.py`),
Streamlit prototype (`app.py`), and FastAPI backend (`backend/`) plus the
React dashboard (`frontend/`).

### Pipeline package

| Module | Responsibility |
|---|---|
| `pipeline/contracts.py` | `PipelineRunner` / `Transcriber` / `HighlightDetector` Protocols — DIP boundaries |
| `pipeline/downloader.py` | yt-dlp download or local file validation; ffprobe corruption check |
| `pipeline/audio_extractor.py` | ffmpeg → 16 kHz mono MP3 |
| `pipeline/transcriber.py` | Back-compat shim. Real impls in `pipeline/transcribers/` (groq default, faster_whisper local, openai_whisper, openai_gpt4o[_mini]). Selected via `--transcriber` / `CLIPER_TRANSCRIBER`. Returns `{"segments", "words"}` |
| `pipeline/highlight_detector.py` | Back-compat shim. Real impls in `pipeline/llm_providers/` (gemini default, openai, openrouter, ollama) sharing `_validation.py` (prompt + JSON validator). Selected via `--llm-provider` / `CLIPER_LLM_PROVIDER` |
| `pipeline/scene_detector.py` | PySceneDetect ContentDetector (threshold 27.0); snaps clip boundaries within ±2s |
| `pipeline/face_tracker.py` | Multi-backend face center sampler: `auto` → SCRFD → MediaPipe → Haar. EMA + deadzone smoothing |
| `pipeline/subtitle_styler.py` | Word-pop ASS karaoke generator. Honors brand-template overrides (font name, sizes, colors, margin) |
| `pipeline/clipper.py` | Public render API: `cut_clip` orchestrates Stage A AV1-safe trim → Stage B render |
| `pipeline/_filter_graph.py` | Pure ffmpeg filter_complex graph construction (reframe + hook drawtext + ass karaoke); no shell calls |
| `pipeline/_render_utils.py` | ffmpeg-arg escaping, font discovery, run_ffmpeg, probe_resolution |
| `pipeline/_srt.py` | Plain SRT export |
| `pipeline/clip_renderer.py` | `render_clip()` + `RenderOptions` dataclass — the per-clip entrypoint used by the CLI loop and the rerender endpoint |

### Backend package

| Module | Responsibility |
|---|---|
| `backend/app.py` | FastAPI instance + CORS + lifespan + router wiring (thin) |
| `backend/api.py` | Back-compat shim re-exporting `app` and `store` |
| `backend/store_singleton.py` | Module-level `JobStore` instance + `get_store()` lookup helper |
| `backend/job_store.py` | SQLite repo for jobs / clips / brand_templates |
| `backend/schemas.py` | Pydantic request/response models |
| `backend/workers.py` | Long-running `run_job` and `rerender_clip` workers; module-level `_pipeline_runner` injection point |
| `backend/routes/system.py` | `/health` |
| `backend/routes/jobs.py` | POST/GET/SSE `/jobs` |
| `backend/routes/clips.py` | GET / PATCH / reaction / file-stream / rerender for `/clips/{id}` |
| `backend/routes/templates.py` | CRUD for `/brand-templates` |
| `backend/routes/agent.py` | POST/GET sessions, POST messages, GET SSE stream for `/agent/sessions/{id}` |
| `backend/agent/runtime.py` | `AgentRuntime` Protocol + StubAgentRuntime (default) + PydanticAIAgentRuntime shell |
| `backend/agent/tools.py` | Declarative JSON-schema specs wrapping JobStore methods (list_jobs, get_clip, patch_clip, rerender_clip…) |

### Frontend (`frontend/`)

React + Vite + Tailwind + Zustand dashboard. Tokens come from
`docs/design-system/vidcliper-dashboard-design.md`. State in
`frontend/src/store/useAppStore.ts`; agent panel state in
`frontend/src/hooks/useAgent.ts`. Three-pane layout:
PipelineSidebar | Workspace | (Inspector or AgentPanel — ⌘K toggle).
See `frontend/README.md`.

### Entry points

`main.py` runs the pipeline sequentially with argparse. `app.py` is a
Streamlit dark-theme UI that drives the same pipeline with live progress
updates and surfaces virality scores + hooks. Backend is started with
`uvicorn backend.api:app --reload`.

## Key Implementation Details

- **Highlight-detection prompt is canonical English** with a strict ffmpeg time contract and an explicit language-mirror rule (output text fields match the transcript's language, not the prompt's). Source: `pipeline/llm_providers/_validation.py::PROMPT_TEMPLATE`. Rationale + cross-source synthesis: `docs/highlight-research.md`.
- **Two-pass render**: Stage A always re-encodes to apply the AV1 trim trick (preseed 30s + filter_complex `trim`/`atrim`), Stage B applies reframe+karaoke+hook in one `filter_complex` graph (`crop,scale,drawtext,ass`).
- **Face-tracked crop** uses a piecewise-linear x expression built from OpenCV samples — capped at 30 anchors per clip via decimation. Falls back to centered crop if no face is ever detected.
- **Karaoke ASS** emits one Dialogue per word, ALL CAPS, 96px on 9:16 / 64px on 16:9, vibrant yellow with thick black outline. Words with on-screen duration <120ms are merged into the next word to avoid strobing.
- **Hook overlay** uses ffmpeg `drawtext` with a discovered system bold font (DejaVu/Liberation/FreeSans/Arial). Reads text from a temp file (`textfile=`) to avoid filter-escaping the user-supplied string. If no system bold font is present, hook is silently skipped.
- **Virality sort**: highlights returned by Gemini are sorted desc by `virality_score`; output filenames `clip_01_*` is the highest-scoring clip.
- All timestamps in the pipeline are in seconds (floats); SRT export converts to `HH:MM:SS,mmm`.

## Environment Variables

| Variable | Purpose |
|---|---|
| `GROQ_API_KEY` | Whisper transcription via Groq API |
| `GEMINI_API_KEY` | Highlight detection via Google Gemini |
