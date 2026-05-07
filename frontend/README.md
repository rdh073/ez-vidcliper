# VidCliper Dashboard

React + Vite + Tailwind + Zustand frontend for the VidCliper FastAPI backend.
Implements the full design system from
`docs/design-system/vidcliper-dashboard-design.md` (base + Sidebar Agent
Assistant extension).

## Layout

```
┌─────────────────────────────────────────────────────────────────────┐
│ Header (⌘K Agent toggle · + New job)                               │
├──────────────┬────────────────────────────────────┬─────────────────┤
│ Pipeline     │ Workspace                          │ Inspector       │
│ Sidebar      │  · JobForm | ProgressPanel         │  · Job          │
│ + history    │  · ClipGallery                     │  · Brand        │
│              │                                    │  · Clip         │
│              │                                    │  ↔ AgentPanel   │
└──────────────┴────────────────────────────────────┴─────────────────┘
                                                       (⌘K toggles)
```

## What's here

**Workspace**
- `JobForm` — every pipeline knob (clips, durations, reframe, tracker, karaoke
  / hook toggles, optional user prompt)
- `ProgressPanel` — live progress via SSE on `/jobs/{id}/events`
- `ClipGallery` + `ClipCard` — sorted by virality score by default; per-clip
  video preview, sub-scores (hook / flow / value / trend), caption, hashtags,
  like / dislike, re-render, MP4 / SRT download. Clicking a card selects it.

**PipelineSidebar (left)**
- Live stage list (Source / Audio / Transcribe / Highlights / Scenes / Render)
  with pending → active → done → failed status, derived from SSE messages
- Collapsible job history with status pill, source line, clip count

**Inspector (right, when agent closed)**
- `JobSettingsPanel` — read-only summary of active job's settings
- `BrandTemplatePanel` — list / create / edit / delete brand templates with
  live caption preview; ASS↔CSS color conversion handled in-component
- `SelectedClipPanel` — title / hook / start / end editor with PATCH +
  re-render buttons; mirrors backend's start<end validation rule

**AgentPanel (right, when agent open via ⌘K)**
- Sidebar agent assistant per the design-system extension. Cyan-only-at-
  composer-focus rule, no chat balloons, tool-call cards always visible,
  token+cost counter in header. Mobile renders as 80vh bottom-sheet.

**State management**
- `frontend/src/store/useAppStore.ts` — Zustand store: jobs, active job, clips,
  events, sort, agentOpen, selectedClipId, error. Single source of truth for
  cross-cutting view state.
- `frontend/src/hooks/useAgent.ts` — agent message state machine (separate
  from the dashboard store; owns the SSE subscription)
- `frontend/src/hooks/useCmdK.ts` — global ⌘K / Ctrl+K bind, skips when
  typing in non-agent inputs

**Accessibility**
- Global `:focus-visible` ring at design-system purple
- `prefers-reduced-motion` collapses transitions globally
- ARIA roles on tabs (`role=tablist` / `role=tab` / `role=tabpanel`)

## Local dev

```bash
# backend
uvicorn backend.app:app --reload

# frontend
cd frontend
npm install
npm run dev
```

Vite proxies `/api/*` → `http://localhost:8000/*`. Override with
`VITE_API_URL=http://other:8000 npm run dev`.

## Build

```bash
npm run build       # outputs to dist/
npm run preview     # preview the static build
```

## Not in scope yet

Per `docs/roadmap.md`:
- Multi-speaker / split-screen layouts (Phase 6 follow-up)
- B-roll picker (Phase 7)
- Social scheduling (Phase 8)
