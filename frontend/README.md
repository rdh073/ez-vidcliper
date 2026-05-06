# VidCliper Dashboard (Phase 2 MVP)

React + Vite + Tailwind frontend for the VidCliper FastAPI backend.

Implements the design tokens and 3-pane layout from
`docs/design-system/vidcliper-dashboard-design.md`.

## What's here

- Job submission form with all pipeline knobs (clips, durations, reframe,
  tracker backend, karaoke / hook toggles, optional user prompt)
- Live progress panel via SSE (`/jobs/{id}/events`)
- Clip gallery sorted by virality score by default — toggle to chronological
- Per-clip card: video preview, sub-scores (hook/flow/value/trend), caption,
  hashtags, like / dislike, re-render, MP4 / SRT download
- Sidebar job history with status pills

## Local dev

Backend (in repo root):

```bash
uvicorn backend.api:app --reload
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Vite proxies `/api/*` → `http://localhost:8000/*`, so the dashboard loads at
http://localhost:5173 with no extra config.

For a non-default backend URL, set `VITE_API_URL` (e.g. `VITE_API_URL=http://insta:8000 npm run dev`).

## Build

```bash
npm run build       # outputs to dist/
npm run preview     # preview the static build
```

## Not yet implemented

These are the Phase 3+ items from `docs/roadmap.md` that remain:

- In-place editing of clip title / hook / start / end (PATCH support
  exists in the backend, just not wired into a form yet)
- Brand templates (Phase 4)
- Multi-speaker / split-screen layouts (Phase 6 follow-up)
- B-roll picker (Phase 7)
- Social scheduling (Phase 8)
