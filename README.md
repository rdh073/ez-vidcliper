# VidCliper AI

VidCliper AI turns long-form videos into short vertical clips. It downloads or
validates a source video, extracts audio, transcribes word-level timestamps,
scores highlight candidates with an LLM, snaps cuts to scene boundaries,
reframes for short-form formats, burns captions, and writes rendered clips plus
metadata.

The project includes a FastAPI backend, a Python video-processing pipeline, and
a React/Vite dashboard with a chat assistant for job and clip workflows.

## Requirements

- Python 3.10+
- Node.js and npm
- FFmpeg and FFprobe on `PATH`
- At least one transcription provider and one LLM provider configured

The default managed stack uses:

```bash
GROQ_API_KEY=...
GEMINI_API_KEY=...
```

## Quick Start

From the repository root:

```bash
bash scripts/dev.sh
```

The script checks system dependencies, creates `venv/`, installs Python and
frontend dependencies, copies `.env.example` to `.env` when needed, and starts:

- Backend: `http://localhost:8000`
- Frontend: `http://localhost:5173`

Override ports when needed:

```bash
CLIPER_BACKEND_PORT=8001 CLIPER_FRONTEND_PORT=5174 bash scripts/dev.sh
```

## Manual Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env

cd frontend
npm install
```

Start services separately:

```bash
venv/bin/uvicorn backend.app:app --host 0.0.0.0 --port 8000 --reload
cd frontend && npm run dev
```

## Configuration

Runtime settings are read from `os.environ`, `.env.local`, `.env`, and code
defaults. The settings UI writes hot-reloadable overrides to `.env.local`.

Common keys:

| Key | Purpose |
| --- | --- |
| `CLIPER_TRANSCRIBER` | `groq`, `faster_whisper`, `vexa`, `fwhisper_remote`, `openai_whisper`, `openai_gpt4o`, or `openai_gpt4o_mini` |
| `CLIPER_LLM_PROVIDER` | `claude_oauth`, `anthropic_api`, `gemini`, `openai`, `openrouter`, `ollama`, `deepseek`, `qwen`, `kimi`, `xai`, or `minimax` |
| `CLIPER_LLM_MODEL` | Optional model override for highlight detection and agent sessions |
| `CLIPER_AGENT_RUNTIME` | `auto`, `live`, or `stub` for the dashboard assistant |
| `CLIPER_OLLAMA_HOST` | Ollama host, default `http://localhost:11434` |
| `CLIPER_YTVID_BASE_URL` | Optional YTVid.Chat-compatible API base URL |

Never commit real API keys. Use `.env.local` for machine-specific overrides.

## Web UI

The dashboard is the primary interface. Use it to upload or select a source,
create clipping jobs, inspect clips, manage b-roll and brand settings, and use
the assistant panel.

![VidCliper dashboard dark theme preview](docs/assets/dashboard-preview-dark.png)

```bash
bash scripts/dev.sh
```

Open `http://localhost:5173`.

## CLI Usage

```bash
python main.py <youtube-url-or-local-video> \
  --clips 5 \
  --min-dur 30 \
  --max-dur 90 \
  --reframe face \
  --output output
```

Useful flags:

| Flag | Purpose |
| --- | --- |
| `--clips` | Number of clips to generate |
| `--min-dur`, `--max-dur` | Clip duration bounds in seconds |
| `--reframe` | `face`, `blur`, `center`, or `none` |
| `--tracker` | `auto`, `scrfd`, `mediapipe`, or `haar` |
| `--transcriber` | Override `CLIPER_TRANSCRIBER` |
| `--llm-provider` | Override `CLIPER_LLM_PROVIDER` |
| `--llm-model` | Override `CLIPER_LLM_MODEL` |
| `--prompt` | Extra guidance for highlight selection |
| `--no-karaoke` | Disable word-pop captions |
| `--no-hook` | Disable the opening hook overlay |

## Provider Options

Transcription providers:

- `groq`: default managed Whisper path with word timestamps.
- `faster_whisper`: local CPU/GPU transcription.
- `vexa`: remote Vexa-compatible transcription service.
- `fwhisper_remote`: remote Faster Whisper/OpenAI-compatible endpoint.
- `openai_whisper`: OpenAI `whisper-1` with word timestamps.
- `openai_gpt4o` / `openai_gpt4o_mini`: lower-WER OpenAI transcription without
  word timestamps; karaoke captions are not available from these outputs.

LLM providers:

- `claude_oauth`: uses existing Claude Code credentials.
- `anthropic_api`, `gemini`, `openai`, `openrouter`, `deepseek`, `qwen`, `kimi`,
  `xai`, `minimax`: API-key providers.
- `ollama`: local or remote Ollama host; set `CLIPER_LLM_MODEL`, for example
  `gpt-oss:20b` or another pulled model.

Example local stack:

```bash
pip install faster-whisper
ollama pull gpt-oss:20b

CLIPER_TRANSCRIBER=faster_whisper \
CLIPER_LLM_PROVIDER=ollama \
CLIPER_LLM_MODEL=gpt-oss:20b \
python main.py video.mp4
```

## Outputs

Each job writes rendered assets under the configured output directory:

```text
output/
  clip_01_<title>.mp4
  clip_01_<title>.srt
  clip_02_<title>.mp4
  clip_02_<title>.srt
  clips_metadata.json
```

Dashboard jobs store state in SQLite at `data/vidcliper.db` by default.

## Architecture

```text
source video
  -> download or validate
  -> extract audio
  -> transcribe segments and words
  -> detect highlights
  -> detect scene boundaries
  -> track faces
  -> render captions and clips
  -> persist metadata
```

Key directories:

| Path | Responsibility |
| --- | --- |
| `backend/` | FastAPI app, routes, settings, job store, assistant runtime |
| `pipeline/` | Downloading, transcription, highlight scoring, scene detection, rendering |
| `pipeline/transcribers/` | Pluggable transcription adapters |
| `pipeline/llm_providers/` | Highlight-detection LLM adapters |
| `frontend/src/` | React dashboard |
| `tests/` | Pytest coverage for backend, agent, providers, and pipeline helpers |
| `docs/` | Design notes, API notes, roadmap, and research |

## Development Commands

```bash
venv/bin/python -m pytest -q
```

Runs the full Python test suite.

```bash
cd frontend && npm run build
```

Type-checks and builds the dashboard.

```bash
cd frontend && npm run lint
```

Runs TypeScript checking without emitting files.

```bash
cd frontend && npm run gen:types
```

Regenerates frontend API types from the backend OpenAPI schema.

## Scripts

Repository helpers:

| Script | Purpose |
| --- | --- |
| `scripts/dev.sh` | One-shot setup and local dev runner for backend plus frontend |
| `scripts/smoke_providers.py` | Smoke-check configured provider integrations |
| `scripts/smoke_pydantic_oauth.py` | Smoke-check the Claude OAuth path through Pydantic-AI |

Frontend npm scripts live in `frontend/package.json`:

| Command | Purpose |
| --- | --- |
| `npm run dev` | Start Vite |
| `npm run build` | Type-check and build |
| `npm run lint` | Type-check only |
| `npm run gen:types` | Regenerate OpenAPI TypeScript types |

## Troubleshooting

- `ffmpeg not found`: install FFmpeg and ensure both `ffmpeg` and `ffprobe` are
  on `PATH`.
- Missing provider errors: set the matching API key or choose a local provider
  in Settings.
- Ollama model errors: pull the model first, for example
  `ollama pull gpt-oss:20b`.
- No karaoke captions: use a transcriber that returns word timestamps.
- Port conflict: set `CLIPER_BACKEND_PORT` or `CLIPER_FRONTEND_PORT`.

## Related Docs

- `AGENTS.md`: contributor and agent workflow guide.
- `docs/backend-api.md`: backend API notes.
- `docs/agent-runtime.md`: assistant runtime details.
- `docs/roadmap.md`: planned work.
