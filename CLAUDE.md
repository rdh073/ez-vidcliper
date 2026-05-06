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

**Web UI:**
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

Two entry points share the same `pipeline/` modules:

| Module | Responsibility |
|---|---|
| `pipeline/downloader.py` | yt-dlp download or local file validation; ffprobe corruption check |
| `pipeline/audio_extractor.py` | ffmpeg → 16kHz mono MP3 |
| `pipeline/transcriber.py` | Groq Whisper Large V3 Turbo, **word-level** + segment timestamps; returns `{"segments", "words"}` |
| `pipeline/highlight_detector.py` | Gemini 2.5 Flash Lite returns JSON list with `virality_score` (0-100) and `hook` (≤8-word overlay text); sorted desc |
| `pipeline/scene_detector.py` | PySceneDetect ContentDetector (threshold 27.0); snaps clip boundaries within ±2s |
| `pipeline/face_tracker.py` | OpenCV haar cascade samples face centers @ 2fps, EMA-smooths trajectory; empty list ⇒ centered fallback |
| `pipeline/subtitle_styler.py` | Word-pop ASS karaoke generator (yellow active word, bold, auto-sized for 9:16/16:9) |
| `pipeline/clipper.py` | Two-pass cut: Stage A AV1-safe trim → tmp. Stage B filter_complex builds reframe (face/blur/center/none) + drawtext hook (first 2.5s) + ass karaoke in one render |

`main.py` runs the pipeline sequentially with argparse. `app.py` is a Streamlit dark-theme UI that drives the same pipeline with live progress updates and surfaces virality scores + hooks.

## Key Implementation Details

- **Gemini prompt is in Indonesian (Bahasa Indonesia)** — intentional. Don't translate without testing highlight quality.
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
