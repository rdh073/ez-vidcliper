# VidCliper AI

VidCliper AI is an OpusClip-style auto-clipper for turning long-form videos into short vertical clips. It downloads or validates a source video, extracts audio, transcribes word-level timestamps, uses Gemini to pick high-potential highlights, snaps cuts to scene boundaries, reframes clips for short-form platforms, burns karaoke captions, and overlays a short hook.

## Current Features

| Area | Status |
| --- | --- |
| YouTube/local input | `yt-dlp` download and local video validation |
| Audio extraction | FFmpeg to 16 kHz mono MP3 |
| Transcription | Groq Whisper Large V3 Turbo with segment and word timestamps |
| Highlight detection | Gemini returns title, hook, reason, and `virality_score` |
| Scene snapping | PySceneDetect content boundaries with nearby timestamp snapping |
| Reframing | Face-tracked 9:16, blurred 9:16, center crop, or original frame |
| Captions | ASS karaoke word-pop captions burned by FFmpeg |
| Hook overlay | First 2.5 seconds via FFmpeg `drawtext` |
| Outputs | MP4 clips, SRT files, and `clips_metadata.json` |

## Requirements

- Python 3.10+
- FFmpeg and FFprobe available on `PATH`
- `GROQ_API_KEY`
- `GEMINI_API_KEY`

## Setup

One-shot — handles venv, pip install, npm install, copies `.env.example`, and
starts both servers (backend on :8000, frontend on :5173):

```bash
bash scripts/dev.sh
```

Re-running on an already-set-up tree skips installs (the script tracks
`requirements.txt`'s sha256 + `frontend/node_modules` mtime). Override with
`CLIPER_BACKEND_PORT=8001 CLIPER_FRONTEND_PORT=5174 bash scripts/dev.sh`.

Manual setup if you'd rather not use the runner:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cd frontend && npm install
```

Fill `.env` with at minimum:

```bash
GROQ_API_KEY=...
GEMINI_API_KEY=...     # or another supported LLM API key
```

## Run The Web UI

The modern dashboard is what `scripts/dev.sh` starts. The legacy Streamlit
prototype is still around:

```bash
streamlit run app.py
```

## Run The CLI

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
| `--min-dur` | Minimum clip duration in seconds |
| `--max-dur` | Maximum clip duration in seconds |
| `--reframe` | `face`, `blur`, `center`, or `none` |
| `--tracker` | `auto`, `mediapipe`, `haar`, `scrfd` (face backend) |
| `--transcriber` | `groq`, `faster_whisper`, `vexa`, `openai_whisper`, `openai_gpt4o`, `openai_gpt4o_mini` |
| `--llm-provider` | `claude_oauth`, `anthropic_api`, `gemini`, `openai`, `openrouter`, `ollama`, `deepseek`, `qwen`, `kimi`, `xai`, `minimax` |
| `--llm-model` | Model override, e.g. `gpt-4o-mini`, `anthropic/claude-haiku-4.5`, `llama3.1:8b` |
| `--prompt` | Natural-language guidance for highlight selection |
| `--no-karaoke` | Disable burned word-pop captions |
| `--no-hook` | Disable the opening hook overlay |
| `--output` | Output directory |

## Provider matrix — pick by budget

Every pluggable slot has multiple backends. Default is the cheapest *managed* path; swap to a free local one if you have the hardware, or a paid one if you want better quality.

### Transcription (`--transcriber` / `CLIPER_TRANSCRIBER`)

| Provider | Cost | Word timestamps | Setup |
| --- | --- | --- | --- |
| `groq` (default) | Free tier + $0.04/hr | ✅ | `GROQ_API_KEY` |
| `faster_whisper` | **Free local** | ✅ | `pip install faster-whisper`; CPU or any CUDA GPU |
| `vexa` | remote service | ✅ | `CLIPER_VEXA_BASE_URL`, default model `large-v3-turbo` |
| `openai_whisper` | $0.006/min | ✅ | `pip install openai`; `OPENAI_API_KEY` |
| `openai_gpt4o_mini` | $0.003/min | ❌ (karaoke auto-disabled) | same as above |
| `openai_gpt4o` | $0.006/min | ❌ (karaoke auto-disabled) | same as above |

### Highlight LLM (`--llm-provider` + `--llm-model` / `CLIPER_LLM_PROVIDER` + `CLIPER_LLM_MODEL`)

Auto-selection: when `CLIPER_LLM_PROVIDER` is unset, picks a configured API-key provider first, then `claude_oauth` if `~/.claude/.credentials.json` exists, otherwise `gemini`.

| Provider | Default model | Cost | Setup |
| --- | --- | --- | --- |
| `claude_oauth` | `claude-haiku-4-5` | **Free for Pro/Max subscribers** | run `claude` CLI once to log in; uses your existing subscription |
| `anthropic_api` | `claude-haiku-4-5` | $1/$5 per 1M (Haiku 4.5) | `ANTHROPIC_API_KEY` from console.anthropic.com |
| `gemini` | `gemini-2.5-flash-lite` | Free tier + $0.10/$0.40 per 1M | `GEMINI_API_KEY` |
| `ollama` | (you choose) | **Free local** | install Ollama, `ollama pull llama3.1:8b`, set `CLIPER_LLM_MODEL` |
| `openai` | `gpt-4o-mini` | $0.15/$0.60 per 1M | `OPENAI_API_KEY` |
| `openrouter` | `google/gemini-2.5-flash-lite` | provider rate + 5.5% | `OPENROUTER_API_KEY`; one key for 300+ models |
| `deepseek` | `deepseek-chat` | $0.27/$1.10 per 1M (V3) | `DEEPSEEK_API_KEY` |
| `qwen` | `qwen-plus` | varies by model | `DASHSCOPE_API_KEY` (alias `QWEN_API_KEY`); override base via `CLIPER_DASHSCOPE_BASE_URL` |
| `kimi` | `kimi-k2-0905-preview` | varies by model | `MOONSHOT_API_KEY` (alias `KIMI_API_KEY`); override base via `CLIPER_MOONSHOT_BASE_URL` |
| `xai` | `grok-2-latest` | varies by model | `XAI_API_KEY` |
| `minimax` | `MiniMax-M2` | varies by model | `MINIMAX_API_KEY`; override base via `CLIPER_MINIMAX_BASE_URL` |

### Dashboard agent runtime (`CLIPER_AGENT_RUNTIME`)

The React dashboard ships with a sidebar agent (⌘K). Pick the runtime that backs it:

| Runtime | Cost | Setup |
| --- | --- | --- |
| `auto` (default) | — | picks `live` when an API-key provider or Claude Code credentials exist, else `stub` |
| `stub` | Free | none — emits a scripted demo stream so the UI works without an LLM |
| `live` | provider-dependent | pydantic-ai for generic providers (gemini / openai / anthropic_api / etc.) and a direct Anthropic Messages API streamer for `claude_oauth`; supports streaming + dashboard tools |

The `live` runtime's Claude OAuth path sends Anthropic's required gate headers
automatically: the Claude Code + OAuth `anthropic-beta` betas, the
`x-anthropic-billing-header` for attribution, and prepends the Agent SDK
system-prompt prefix. Override the billing app id with `CLIPER_BILLING_APP_ID`
and the credentials path with `CLIPER_CLAUDE_CREDS`.

The dashboard agent also has YTVid.Chat tools for YouTube video knowledge:
`ytvid_ingest_video`, `ytvid_get_summary`, and `ytvid_chat`. They use the public
`https://ytvid.chat` API by default; override with `CLIPER_YTVID_BASE_URL`.

### Face tracker (`--tracker`)

| Backend | License | Speed / accuracy | Install |
| --- | --- | --- | --- |
| `haar` | BSD (bundled) | ~18 FPS / 70% mAP | always available |
| `mediapipe` | Apache-2.0 | ~200 FPS / 85% mAP | `pip install mediapipe` |
| `scrfd` | Apache-2.0 | ~5ms / 95% mAP (Easy) | `pip install insightface onnxruntime` |
| `auto` | — | picks `scrfd → mediapipe → haar` | — |

### Example: fully free local stack

```bash
pip install faster-whisper insightface onnxruntime
ollama pull llama3.1:8b

CLIPER_TRANSCRIBER=faster_whisper \
CLIPER_LLM_PROVIDER=ollama \
CLIPER_LLM_MODEL=llama3.1:8b \
python main.py video.mp4 --tracker scrfd
```

### Example: budget paid via OpenRouter

```bash
pip install openai
export OPENROUTER_API_KEY=sk-or-...

python main.py video.mp4 \
  --llm-provider openrouter \
  --llm-model anthropic/claude-haiku-4.5
```

## Output

Each run writes:

```text
output/
  clip_01_<title>.mp4
  clip_01_<title>.srt
  clip_02_<title>.mp4
  clip_02_<title>.srt
  clips_metadata.json
```

`clips_metadata.json` includes clip index, title, hook, reason, virality score, start/end timestamps, duration, output format, reframe mode, and file paths.

## Architecture

The current pipeline is intentionally simple and sequential:

```text
source video
  -> download/validate
  -> extract audio
  -> transcribe words
  -> detect highlights
  -> detect scenes
  -> track faces
  -> generate ASS captions
  -> render clips
  -> write metadata
```

Core modules live in `pipeline/`:

| Module | Responsibility |
| --- | --- |
| `downloader.py` | Download YouTube video or validate local file |
| `audio_extractor.py` | Extract MP3 audio with FFmpeg |
| `transcriber.py` | Groq Whisper transcription with word timestamps |
| `highlight_detector.py` | Gemini prompt and highlight validation |
| `scene_detector.py` | PySceneDetect boundary detection and snapping |
| `face_tracker.py` | OpenCV Haar face center tracking |
| `subtitle_styler.py` | ASS karaoke subtitle generation |
| `clipper.py` | FFmpeg render pipeline, SRT export, filename helpers |

## Related Docs

- `docs/opusclip-research.md` explains the OpusClip-like feature target.
- `docs/dev-stack.md` recommends the next development stack.
- `docs/roadmap.md` breaks the work into implementation phases.
