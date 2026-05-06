# OpusClip-Like Research

This document summarizes Exa-backed research on what an OpusClip-like product needs and how this repo compares today.

## Product Target

OpusClip is not only a renderer. The product combines ingestion, AI clip selection, editing, brand controls, social export, and scheduling.

| Capability | OpusClip Pattern | Repo Status |
| --- | --- | --- |
| Source ingestion | Upload local files and submit links | Partial: YouTube URLs and local files |
| AI instructions | Prompt the AI before clip generation | Missing |
| Clip ranking | Virality score sorted high to low | Present: `virality_score` from Gemini |
| Scoring basis | Hook, flow, value, trend, prompt relevance | Partial: prompt mentions viral quality but not structured sub-scores |
| Multimodal clipping | Visual, audio, and sentiment cues for low-dialogue videos | Missing |
| Auto reframe | Track speakers/objects for 9:16, 1:1, 16:9 | Partial: face-centered 9:16 only |
| Captions | Custom animated captions and keyword highlighting | Partial: fixed ASS karaoke style |
| Brand templates | Aspect ratio, layout, captions, logo, CTA, intro/outro | Missing |
| AI B-roll | Contextual generated or stock B-roll | Missing |
| Result page | Preview, sort/filter, like/dislike, edit, export | Partial: Streamlit result display |
| Export | HD download, SRT, XML for Premiere/DaVinci | Partial: MP4 and SRT only |
| Scheduler | Bulk schedule with descriptions and hashtags | Missing |

## Official OpusClip References

| Source | Key Findings |
| --- | --- |
| https://help.opus.pro/docs/introduction | OpusClip supports URL/file input, AI instructions, browser editor, HD download, XML export, and scheduling. |
| https://help.opus.pro/docs/article/virality-score | Virality score is 0-99, sorted high to low, and based on hook, flow, value, trend, and prompt relevance. |
| https://help.opus.pro/docs/article/9947095-clip-anything | ClipAnything uses visual, audio, and sentiment cues, then rates scenes by virality potential. |
| https://help.opus.pro/docs/article/how-to-add-a-brand-template | Brand templates cover aspect ratio, layout, caption style, logo/CTA overlays, intro/outro, emojis, and transitions. |
| https://help.opus.pro/docs/article/ai-broll | AI B-roll can be generated, moved, trimmed, extended, reframed, and regenerated. Pexels is the current stock provider. |
| https://help.opus.pro/docs/article/bulk-scheduler | Bulk scheduling orders clips, sets start/frequency, and generates descriptions and hashtags. |
| https://help.opus.pro/docs/article/get-clips-faq-1 | Result pages include titles/descriptions, transcript review, virality score, editor, exports, project management, likes/dislikes, sort, and filter. |

## Open-Source Reference Projects

| Project | Stack Signal |
| --- | --- |
| SupoClip | Next.js, FastAPI, Redis/ARQ worker, PostgreSQL, file storage, SSE progress, clip metadata persistence |
| OpenClip | FastAPI, Next.js, SQLite, WebSocket progress, FFmpeg, MediaPipe, local-first storage |
| vid-clipper | Python backend, React/Vite/Tailwind dashboard, local JSON storage, faster-whisper, OpenRouter, YOLO/MediaPipe/Haar fallback |
| ClipPro | Transcript-first Whisper/Gemini flow, scene detection, ASS karaoke captions, thumbnails, winner learning |
| ClipsAI | WhisperX, Pyannote diarization, transcript-based clip finding, speaker-aware resizing |

## Research Takeaways

The strongest implementation pattern is a Python video engine wrapped by a job-oriented API. Video processing should run outside HTTP request handlers because downloading, transcription, face tracking, and FFmpeg renders are long-running and failure-prone.

The repo already has the valuable hard part: a working FFmpeg/transcription/highlight/reframe pipeline. The next product gap is not another algorithm first. It is job state, persistence, previews, editing controls, and repeatable project history.

## Priority Gaps

1. Add persistent jobs and clip records.
2. Add a real dashboard with progress and history.
3. Add editable clip start/end/title/hook before re-render.
4. Add brand templates for captions, overlays, intro/outro, and aspect ratio.
5. Add smarter scoring with Hook/Flow/Value/Trend sub-scores.
6. Add MediaPipe or YOLO tracking before attempting broad multimodal ClipAnything-style features.
7. Add social metadata generation before real platform scheduling.
