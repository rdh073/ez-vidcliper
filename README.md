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

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill `.env` with:

```bash
GROQ_API_KEY=...
GEMINI_API_KEY=...
```

## Run The Web UI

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
| `--no-karaoke` | Disable burned word-pop captions |
| `--no-hook` | Disable the opening hook overlay |
| `--output` | Output directory |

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
