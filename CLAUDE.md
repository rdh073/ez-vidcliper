# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Does

VidCliper AI extracts short highlight clips from long-form videos (YouTube URLs or local files) using AI. The pipeline: downloads → extracts audio → transcribes (Groq Whisper) → detects highlights (Gemini) → snaps to scene boundaries → cuts clips with ffmpeg.

Output per run: numbered MP4s (`clip_01_Title.mp4`, ...), matching `.srt` files, and `clips_metadata.json`.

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
python main.py <youtube-url-or-local-file> [--clips 5] [--min-dur 30] [--max-dur 180] [--vertical] [--burn-subs] [--output output/]
```

## Architecture

Two entry points share the same `pipeline/` modules:

| Module | Responsibility |
|---|---|
| `pipeline/downloader.py` | yt-dlp download or local file validation; ffprobe corruption check |
| `pipeline/audio_extractor.py` | ffmpeg → 16kHz mono MP3 (Whisper optimal format) |
| `pipeline/transcriber.py` | Groq Whisper Large V3 Turbo; returns segments with timestamps |
| `pipeline/highlight_detector.py` | Gemini 2.5 Flash Lite; prompt returns JSON highlight list |
| `pipeline/scene_detector.py` | PySceneDetect ContentDetector (threshold 27.0); snaps clip boundaries to real cuts within ±2s |
| `pipeline/clipper.py` | ffmpeg cutting; vertical mode uses blur+overlay filter_complex |

`main.py` runs the pipeline sequentially with argparse. `app.py` is a Streamlit dark-theme UI that drives the same pipeline with live progress updates.

## Key Implementation Details

- **Gemini prompt is in Indonesian (Bahasa Indonesia)** — this is intentional. Don't translate it without testing highlight quality.
- **`highlight_detector.py`** validates Gemini's JSON response: clamps durations, fixes swapped timestamps, and handles parse failures gracefully.
- **Vertical clips (9:16)** use `filter_complex` with a blurred background + centered scaled overlay — not simple cropping.
- **`scene_detector.py`** snaps clip boundaries to natural scene cuts (within 2s tolerance) to avoid mid-motion cuts.
- **AV1 keyframe issue** in `clipper.py`: uses preseed buffer via `filter_complex` to handle modern codec keyframe alignment.
- All timestamps in the pipeline are in seconds (floats); SRT export converts to `HH:MM:SS,mmm` format.

## Environment Variables

| Variable | Purpose |
|---|---|
| `GROQ_API_KEY` | Whisper transcription via Groq API |
| `GEMINI_API_KEY` | Highlight detection via Google Gemini |
