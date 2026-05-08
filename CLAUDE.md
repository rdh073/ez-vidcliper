# CLAUDE.md

Guidance for Claude Code working in this repository.

## What This Project Does

VidCliper AI is an OpusClip-style auto-clipper for long-form video. It downloads (YouTube URL or local file), extracts audio, transcribes word-level, scores+ranks highlight clips with an LLM, snaps them to scene boundaries, face-tracks the reframe to vertical, and renders MP4s with karaoke captions and a hook overlay on the first 2.5s.

Output per run: numbered MP4s sorted by virality score, matching `.srt` files, and `clips_metadata.json` (per-clip `virality_score`, `hook`, `reframe`, timing).

## Setup

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in keys you actually use
```

Requires `ffmpeg` and `ffprobe` system-wide. The dashboard's agent panel additionally uses Claude Code OAuth (`~/.claude/.credentials.json`) when present — no extra setup beyond having logged in via the `claude` CLI once.

## Running

**Dashboard (FastAPI + React):**

```bash
# backend on :8001 (or use scripts/dev.sh for backend + Vite together)
uvicorn backend.app:app --reload --port 8001
# frontend on :5173
cd frontend && npm install && npm run dev
```

Three-pane layout: PipelineSidebar (left) | Workspace (center) | Inspector or AgentPanel (right, ⌘K toggles). Pane sizes persisted in `usePaneLayout`. App state in `useAppStore`, agent in `useAgentStore` (Zustand + persist).

**CLI:**

```bash
python main.py <youtube-url-or-local-file> \
    [--clips 5] [--min-dur 30] [--max-dur 90] \
    [--reframe face|blur|center|none] \
    [--no-karaoke] [--no-hook] [--output output/]
```

Default reframe is `face`. Karaoke + hook are on by default.

## Architecture

CLI (`main.py`) and FastAPI backend (`backend/`) share the same `pipeline/` modules. The React dashboard (`frontend/`) talks to the backend over REST + SSE.

### Pipeline package

| Module | Responsibility |
|---|---|
| `pipeline/downloader.py` | yt-dlp download or local-file validation; ffprobe corruption check |
| `pipeline/audio_extractor.py` | ffmpeg → 16 kHz mono MP3 |
| `pipeline/transcriber.py` | Back-compat shim. Real impls in `pipeline/transcribers/` (`groq` default, `faster_whisper`, `vexa`, `fwhisper_remote`, `openai_whisper`, `openai_gpt4o[_mini]`). Selected via `--transcriber` / `CLIPER_TRANSCRIBER`. Returns `{"segments", "words"}` |
| `pipeline/highlight_detector.py` | Back-compat shim. Real impls in `pipeline/llm_providers/` (`gemini` default, `claude_oauth`, `anthropic_api`, `openai`, `openrouter`, `ollama`, `deepseek`, `qwen`, `kimi`, `xai`, `minimax`) sharing `_validation.py` (prompt + JSON validator). Selected via `--llm-provider` / `CLIPER_LLM_PROVIDER` |
| `pipeline/_claude_oauth_auth.py` | Reads/refreshes `~/.claude/.credentials.json`, builds the canonical Claude Code header set + multi-block system shape, exposes `prepare_claude_oauth_messages_body` for body normalization |
| `pipeline/scene_detector.py` | PySceneDetect ContentDetector (threshold 27.0); snaps clip boundaries within ±2s |
| `pipeline/face_tracker.py` | Multi-backend face center sampler: `auto` → SCRFD → MediaPipe → Haar. EMA + deadzone smoothing |
| `pipeline/subtitle_styler.py` | Word-pop ASS karaoke generator. Honors brand-template overrides |
| `pipeline/clipper.py` | Public render API: `cut_clip` orchestrates Stage A AV1-safe trim → Stage B render |
| `pipeline/_filter_graph.py` | Pure ffmpeg filter_complex graph construction (reframe + hook drawtext + ass karaoke); no shell calls |
| `pipeline/_render_utils.py` | ffmpeg-arg escaping, font discovery, run_ffmpeg, probe_resolution |
| `pipeline/_srt.py` | Plain SRT export |
| `pipeline/clip_renderer.py` | `render_clip()` + `RenderOptions` — per-clip entrypoint used by the CLI loop and the rerender endpoint |

### Backend package

| Module | Responsibility |
|---|---|
| `backend/app.py` | FastAPI instance + CORS + lifespan + router wiring (thin) |
| `backend/contracts.py` | `PipelineRunner` Protocol — boundary between routes and the worker |
| `backend/store_singleton.py` | Module-level `JobStore` instance + `get_store()` lookup |
| `backend/job_store.py` | SQLite repo for jobs / clips / brand_templates |
| `backend/job_capabilities.py` | Per-job capability flags (multimodal, attachments, etc.) |
| `backend/schemas.py` | Pydantic request/response models |
| `backend/workers.py` | Long-running `run_job` and `rerender_clip` workers; module-level `_pipeline_runner` injection point |
| `backend/settings.py` | `BaseSettings` view of the env surface (`.env` + `.env.local` layered) + `apply_env_patch` (writes `.env.local` and mutates `os.environ`) |
| `backend/settings_reload.py` | `bust_settings_caches()` — clears provider catalog + agent runtime caches after PATCH |
| `backend/provider_status.py` | Pure helpers: `setting_has_value`, `missing_for_llm_provider`, `missing_for_transcriber`, `ollama_kind` (local-vs-remote based on host) — shared by routes and tests |
| `backend/routes/system.py` | `/health` |
| `backend/routes/jobs.py` | POST/GET/SSE `/jobs` |
| `backend/routes/clips.py` | GET/PATCH/reaction/file-stream/rerender for `/clips/{id}` |
| `backend/routes/templates.py` | CRUD for `/brand-templates` |
| `backend/routes/broll.py` | B-roll register/upload/search (+ Pexels) |
| `backend/routes/agent.py` | POST/GET sessions, POST messages, GET SSE stream, `/agent/providers` catalog with live model fetchers |
| `backend/routes/settings.py` | GET/PATCH `/settings` — readiness invariants, Local-vs-External taxonomy, dynamic option lists (provider/model dropdowns), `model_key_links`, `models_by_provider`, `relevance` filter map |
| `backend/agent/runtime.py` | `AgentRuntime` Protocol + `StubAgentRuntime` (default) + `LiveAgentRuntime` (pydantic-ai for every provider, plus the OAuth fingerprint-scrub hook) |
| `backend/agent/tools.py` | Declarative JSON-schema specs wrapping JobStore methods (list_jobs, get_clip, patch_clip, rerender_clip, list_brand_templates, refine_user_prompt, …) |
| `backend/agent/ytvid_chat.py` | Helper for the YouTube-aware agent flows |

### Frontend (`frontend/`)

React 19 + Vite 7 + Tailwind v4 + Zustand 5. Three-pane shell with persisted sizes. Key pieces:

| Module | Responsibility |
|---|---|
| `frontend/src/lib/api.ts` | Backend client — typed wrappers + `SettingsResponse` / `SettingsEntry` / `SettingsOption` types |
| `frontend/src/store/useAppStore.ts` | App state (selected job/clip, sort, modal flags) |
| `frontend/src/store/useAgentStore.ts` | Per-session agent panel state, persisted (Zustand persist middleware) |
| `frontend/src/store/usePaneLayout.ts` | Pane visibility + sizes |
| `frontend/src/hooks/useAgent.ts` | Streaming agent client (SSE → typed events) |
| `frontend/src/hooks/useAgentProviderCatalog.ts` | `/agent/providers` consumer with cache |
| `frontend/src/hooks/useCmdK.ts` / `useKeyboardShortcuts.ts` | Global keyboard surface |
| `frontend/src/components/layout/` | `PaneHeader`, `PaneSplitter`, `PaneStrip` |
| `frontend/src/components/SearchableCombobox.tsx` | WAI-ARIA combobox: filter-as-you-type, kind badges, "needs setup" markers, free-text fallback. Used everywhere a `<select>` would be too sparse |
| `frontend/src/components/SettingsModal.tsx` | Tabbed Settings UI — readiness pills, dirty-only PATCH, provider→model dependency dropdowns, datalist-style searchable inputs |
| `frontend/src/components/agent/` | `AgentPanel`, `AgentProviderSwitch`, `Composer`, `MessageStream`, `AssistantMessage` / `UserMessage` / `ToolCallCard`, `CommandPalette`, `slashCommands` |
| `frontend/src/components/inspector/` | `JobSettingsPanel`, `SelectedClipPanel`, `BrandTemplatePanel`, `BrollPanel` |

### Entry points

`main.py` runs the pipeline sequentially (argparse). The FastAPI backend starts via `uvicorn backend.app:app` (or `scripts/dev.sh` for backend + Vite together).

## Key Implementation Details

### Pipeline

- **Highlight prompt** is canonical English with a strict ffmpeg time contract and an explicit language-mirror rule (text fields match the transcript's language, not the prompt's). Source: `pipeline/llm_providers/_validation.py::PROMPT_TEMPLATE`.
- **Two-pass render**: Stage A always re-encodes for the AV1 trim trick (preseed 30s + filter_complex `trim`/`atrim`); Stage B applies reframe + karaoke + hook in a single `filter_complex` graph (`crop,scale,drawtext,ass`).
- **Face-tracked crop** uses a piecewise-linear x expression built from OpenCV samples — capped at 30 anchors per clip. Falls back to centered crop if no face is detected.
- **Karaoke ASS** emits one Dialogue per word, ALL CAPS, 96px on 9:16 / 64px on 16:9. Words with on-screen duration <120ms merge into the next word to avoid strobing.
- **Hook overlay** uses ffmpeg `drawtext` reading from a `textfile=` to bypass filter-escaping. Skipped silently if no system bold font is found.
- **Virality sort**: highlights returned by the LLM are sorted desc by `virality_score`; `clip_01_*` is the highest-scoring clip.
- All pipeline timestamps are seconds (floats); SRT export converts to `HH:MM:SS,mmm`.

### Transcribers

- `fwhisper_remote` auto-detects the server protocol via `GET /openapi.json`: `/v1/audio/transcriptions` (Speaches / faster-whisper-server / OpenAI-compat) vs `/v1/transcribe` (legacy FastAPI shim). Sends the right multipart shape per flavor; per-base-URL cached for 10 min.
- `vexa` and `fwhisper_remote` carry baked-in default base URLs so they're "ready" without env config.
- "auto" / blank language values map to autodetect (server-side default).
- `CLIPER_FWHISPER_REMOTE_BEAM_SIZE=auto` causes the param to be omitted so the server picks its own default.

### LLM provider auto-pick

Order when `CLIPER_LLM_PROVIDER` is unset (`pipeline.llm_providers.default_provider_name`):

1. `claude_oauth` if `~/.claude/.credentials.json` exists — Pro/Max subscription quota beats per-token API-key billing.
2. First configured API-key provider (`gemini`, `openai`, `anthropic_api`, `openrouter`, …) in registry order.
3. Fallback: `gemini`.

The `/settings` and `/agent/providers` routes mirror this ordering so the agent panel and the highlight detector pick the same default.

### Claude OAuth canonical request shape

Anthropic's OAuth gate fingerprints requests for rate-limit bucketing. To land in the same bucket as the real Claude Code CLI, our requests must look like Node SDK 0.74.0 + the canonical Claude Code body shape:

- Headers (per `pipeline/_claude_oauth_auth.py::auth_headers`): `Authorization: Bearer`, `anthropic-beta` carrying the full 9-beta canonical list (claude-code, oauth, interleaved-thinking, context-management, prompt-caching-scope, structured-outputs, fast-mode, redact-thinking, token-efficient-tools), `anthropic-version: 2023-06-01`, `User-Agent: claude-cli/2.1.126 (external, cli)`, `X-App: cli`, the Stainless-* set pinned to Node values, `X-Claude-Code-Session-Id` (stable per-process), `x-client-request-id` (per-request UUID), `Connection: keep-alive`, stream-aware `Accept-Encoding`.
- URL: `/v1/messages?beta=true`.
- Body `system` field: ordered list of text blocks `[billing-attribution, agent-sdk-prefix, instructions]` — the gate substring-scans the first block for `x-anthropic-billing-header:`. Built by `system_blocks_with_prefix()`.
- Billing attribution: `x-anthropic-billing-header: cc_version=2.1.126.88c; cc_entrypoint=cli; cch=00000;` (no real attestation hash; the placeholder is accepted).

### Agent runtime — pydantic-ai for every provider

`backend/agent/runtime.py::LiveAgentRuntime` builds a `pydantic_ai.Agent` per turn and forwards `agent.iter()` events to the SSE stream. Provider routing happens at Agent-build time:

- `claude_oauth` — `AnthropicProvider` wrapping a custom `AsyncAnthropic` whose `auth_token` is the OAuth bearer and whose `default_headers` carry the Claude Code beta gate. The `AsyncAnthropic` is constructed with a custom `httpx.AsyncClient` whose request hook (`_scrub_python_sdk_fingerprint`) is **load-bearing**: it
  - drops Python-SDK tells (`x-stainless-async`, `x-stainless-read-timeout`),
  - normalizes merged values that the SDK + our `default_headers` both set (`x-stainless-os: Linux, MacOS` → `MacOS`; `x-stainless-timeout: 600, 600` → `600`),
  - pins `accept-encoding` to the Node SDK's set including `br`,
  - stamps a per-request `x-client-request-id`,
  - appends `?beta=true` when missing,
  - rewrites the body's `system` field from string → multi-block via `prepare_claude_oauth_messages_body`, with `request.stream = httpx.ByteStream(...)` and `_content` reset so httpx actually sends the new bytes.
- Anthropic-shaped models also opt into `AnthropicModelSettings(anthropic_cache=True, anthropic_cache_tool_definitions=True)` — cache `instructions` is **deliberately off** so the system prompt stays as a plain top-level structure where the OAuth gate's parser reads the billing line at offset 0.
- All other providers use the corresponding pydantic-ai model class with provider-prefixed strings (`anthropic:`, `openai:`, etc.).

The 429 surface is friendly: `_format_runtime_error` parses `Retry-After` and surfaces a one-line "burst limit" vs "subscription window" hint instead of dumping the SDK traceback.

### Settings hot-reload

`PATCH /settings` writes `.env.local` AND mutates `os.environ` AND calls `bust_settings_caches()`. Every `os.environ.get(...)` callsite picks up the change on next read; the agent runtime + provider catalog re-resolve. Storage paths and `CLIPER_CLAUDE_CREDS` are NOT in `ALLOWED_PATCH_KEYS` because in-process state would go stale.

`/settings` GET surfaces:

- Sections (providers / transcription / external / advanced) with per-row `label`, `description`, `secret`, `editable`, `options`, `input` ("select" | "datalist"), and per-option `kind` ("local" | "external") + `unconfigured` markers.
- Health invariants (`llm_provider`, `transcriber` — selected, ready, missing keys, explicit?).
- `relevance` map — per-key `{dependency_key: [allowed_values]}` so the modal hides irrelevant rows as the user toggles `CLIPER_TRANSCRIBER`.
- `model_key_links` — `CLIPER_LLM_MODEL` ↔ `CLIPER_LLM_PROVIDER` etc. so the model dropdown re-populates as the provider is changed before save.
- `models_by_provider` — live-fetched (gemini/openai/openrouter, ollama via `/api/tags`, fwhisper_remote via `/v1/models` or `/v1/capabilities`) or static catalog per provider.

## Environment Variables

The full surface is modeled in `backend/settings.py`. Common ones:

| Variable | Purpose |
|---|---|
| `GROQ_API_KEY` | Groq Whisper transcription (default) |
| `GEMINI_API_KEY` | Gemini LLM (default highlight detector) |
| `ANTHROPIC_API_KEY` | Anthropic API-key path |
| `OPENAI_API_KEY` | OpenAI Whisper / gpt-4o transcription + `openai` LLM |
| `OPENROUTER_API_KEY` / `XAI_API_KEY` / `DEEPSEEK_API_KEY` / `DASHSCOPE_API_KEY` / `QWEN_API_KEY` / `MOONSHOT_API_KEY` / `KIMI_API_KEY` / `MINIMAX_API_KEY` | Per-vendor LLM keys |
| `PEXELS_API_KEY` | Pexels stock B-roll search |
| `CLIPER_LLM_PROVIDER` / `CLIPER_LLM_MODEL` | Pin highlight-detector provider/model |
| `CLIPER_TRANSCRIBER` | Pin transcriber (`groq` / `faster_whisper` / `vexa` / `fwhisper_remote` / `openai_whisper` / `openai_gpt4o[_mini]`) |
| `CLIPER_OLLAMA_HOST` | Local or remote Ollama URL (defaults `http://localhost:11434`) |
| `CLIPER_VEXA_BASE_URL` / `CLIPER_FWHISPER_REMOTE_BASE_URL` | Override remote-transcription endpoints |
| `CLIPER_AGENT_RUNTIME` | `auto` / `live` / `stub` |
| `CLIPER_CLAUDE_CREDS` | Override `~/.claude/.credentials.json` location (mainly for tests) |

`.env.local` is written by PATCH `/settings`; `.env` is the checked-in baseline. Both are gitignored.

## Tests

```bash
pytest -q                  # full suite
pytest tests/test_settings_route.py -q
pytest tests/test_claude_oauth.py -q
```

Tests assert load-bearing behaviors (canonical OAuth header + multi-block system shape, fingerprint-scrub hook output, provider auto-pick order, dirty-only PATCH, relevance gating). Add tests when changing those.
