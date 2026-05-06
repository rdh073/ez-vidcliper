# Roadmap

This roadmap prioritizes turning the current working pipeline into an OpusClip-like product without overbuilding too early.

## Status snapshot

| Phase | Title | State |
| --- | --- | --- |
| 0 | Stabilize Current Engine | ✅ Done |
| 1 | Job Backend | ✅ Done (FastAPI + SQLite + SSE; uses BackgroundTasks not Redis — sufficient local-first) |
| 2 | Dashboard | ✅ Full (Zustand + 3-pane: PipelineSidebar / Workspace / Inspector or AgentPanel) |
| 3 | Clip Review and Re-Render | ✅ Done (PATCH /clips, POST /clips/{id}/rerender, like/dislike, sort, in-Inspector edit form) |
| 4 | Brand Templates | ✅ Done (caption styling + logo/CTA overlays + intro/outro stitch + aspect ratio presets 9:16/1:1/16:9) |
| Bonus | Sidebar Agent Assistant | ✅ Frontend tree + backend routes + StubAgentRuntime + ClaudeOAuthAgentRuntime (streaming + tool-use loop, free for Claude Code subscribers); PydanticAIAgentRuntime is a documented shell |
| 5 | Better Scoring and Metadata | ✅ Done (hook/flow/value/trend sub-scores, caption/hashtags/cta, user_prompt) |
| 6 | Smarter Reframe | ✅ Done (face/blur/center + split podcast layout + multi-speaker stacked layout; SCRFD/MediaPipe/Haar dispatch + deadzone smoothing) |
| 7 | B-Roll and Export | ✅ Done (per-clip thumbnails, B-roll asset library + upload/Pexels search, ffmpeg overlay+crossfade, FCPXML editor handoff) |
| 8 | Social Scheduling | ⏳ Not started |

## Phase 0: Stabilize Current Engine

Goal: Make the existing CLI/Streamlit pipeline reliable and easy to diagnose.

- Keep the current sequential pipeline in `main.py`.
- Add clear exceptions for missing `GROQ_API_KEY`, `GEMINI_API_KEY`, `ffmpeg`, and `ffprobe`.
- Preserve `clips_metadata.json` as the contract for generated clips.
- Add small tests for edge cases in highlight validation, SRT export, and FFmpeg graph generation.
- Add a sample `.env.example` if it is incomplete.

## Phase 1: Job Backend

Goal: Stop running long video work directly inside UI request flow.

- Add FastAPI backend.
- Add SQLite database for jobs and clips.
- Add Redis queue with RQ or ARQ.
- Move `run_pipeline()` into a worker-compatible orchestration function.
- Persist job states: `queued`, `processing`, `completed`, `failed`.
- Publish progress after each pipeline stage.
- Keep CLI support by calling the same orchestration layer.

Deliverable:

```text
POST /jobs -> job_id
GET /jobs/{id} -> status + clips
GET /jobs/{id}/events -> progress stream
```

## Phase 2: Dashboard

Goal: Replace prototype-only UI with a usable local dashboard.

- Build React/Vite/Tailwind frontend.
- Add create-job form with URL, clip count, duration, reframe mode, karaoke toggle, and hook toggle.
- Add live progress panel.
- Add clip gallery sorted by virality score.
- Add video preview, MP4 download, SRT download, and metadata view.
- Add job history page.

Deliverable:

```text
Local dashboard: submit video -> watch progress -> preview/download clips
```

## Phase 3: Clip Review And Re-Render

Goal: Match the practical OpusClip loop: generate, review, tweak, export.

- Store editable title, hook, start, end, and reason per clip.
- Add trim/extend controls around the selected segment.
- Add `PATCH /clips/{id}` for metadata edits.
- Add `POST /clips/{id}/rerender` for a single clip.
- Add chronological sort and virality sort.
- Add like/dislike state for generated clips.

Deliverable:

```text
User can fix clip timing and hook without rerunning the whole source video.
```

## Phase 4: Brand Templates

Goal: Make outputs recognizable and repeatable.

- Add template model with caption font, size, primary color, active-word color, outline, shadow, and vertical position.
- Add logo/CTA overlay support via FFmpeg.
- Add intro/outro file support.
- Add aspect ratio presets: `9:16`, `1:1`, `16:9`.
- Add layout presets: face crop, blur background, center crop, fit.
- Apply selected template during render.

Deliverable:

```text
One saved style can be reused across jobs and re-renders.
```

## Phase 5: Better Scoring And Metadata

Goal: Move from one generic virality number to actionable clip ranking.

- Change Gemini output schema to include `hook_score`, `flow_score`, `value_score`, `trend_score`, and `overall_score`.
- Keep `virality_score` for backward-compatible metadata only if existing outputs need it.
- Generate platform metadata: title, description, hashtags, short CTA.
- Add prompt field so users can ask for specific moments.
- Add simple feedback loop from liked/disliked clips.

Deliverable:

```text
Clips explain why they ranked high and include ready-to-post metadata.
```

## Phase 6: Smarter Reframe

Goal: Improve visual quality beyond Haar face detection.

- Add MediaPipe face/person tracking.
- Keep Haar as fallback because it is lightweight.
- Add deadzone and smoothing controls to reduce crop jitter.
- Add multi-speaker layout support.
- Add split layout for podcasts/screencasts: top context, bottom face crop.
- Add object tracking later for sports/travel/non-dialogue clips.

Deliverable:

```text
Cleaner 9:16 output for podcasts, interviews, tutorials, and off-center speakers.
```

## Phase 7: B-Roll And Export

Goal: Add higher-level creator features after the core editor works.

- Add Pexels search based on transcript segment keywords.
- Add manual B-roll asset upload.
- Add timeline placement metadata for B-roll.
- Add FFmpeg overlay/crossfade support.
- Add thumbnail generation.
- Add XML export for Premiere/DaVinci after clip timelines are represented cleanly.

Deliverable:

```text
Generated clips can include optional contextual B-roll and editor-friendly exports.
```

## Phase 8: Social Scheduling

Goal: Add publishing workflows only after projects, metadata, and clip review are solid.

- Add scheduled post table.
- Add generated captions/descriptions/hashtags per platform.
- Start with YouTube Shorts.
- Add OAuth and token storage only when publishing is actually implemented.
- Keep manual download/export as the default workflow.

Deliverable:

```text
User can queue reviewed clips for scheduled posting.
```

## Recommended Next Step

Build Phase 1 first. The current engine is good enough to wrap as jobs, and job state will make every later feature easier to test, debug, and expose in a UI.
