/**
 * Zustand store — single source of truth for the dashboard view state.
 *
 * Owns:
 *   - jobs[] (recent runs) and activeJobId
 *   - activeJob detail + clips + sort mode
 *   - SSE progress events for the active job
 *   - agentOpen, selectedClipId, error, view (form|running)
 *
 * Does NOT own:
 *   - agent message stream (lives in useAgent — its own state machine)
 *   - in-flight HTTP request promises (handled by callers)
 *
 * Rationale: the design doc's three-pane layout has cross-cutting state
 * (active job, selected clip, agent open) that multiple components need
 * to read and write. Drilling props through 4 levels was getting noisy.
 */
import { create } from "zustand";

import type { Clip, Job, ProgressEvent, SortMode } from "../types";

type View = "form" | "running";

interface AppState {
  // ── data
  jobs: Job[];
  activeJobId: string | null;
  activeJob: Job | null;
  clips: Clip[];
  events: ProgressEvent[];

  // ── ui
  view: View;
  sort: SortMode;
  agentOpen: boolean;
  selectedClipId: number | null;
  error: string | null;

  // ── actions
  setJobs: (jobs: Job[]) => void;
  setActiveJob: (id: string | null, job?: Job | null) => void;
  setClips: (clips: Clip[]) => void;
  upsertClip: (clip: Clip) => void;
  setSort: (sort: SortMode) => void;
  appendEvent: (event: ProgressEvent) => void;
  resetEvents: () => void;
  setView: (view: View) => void;
  toggleAgent: () => void;
  setAgentOpen: (open: boolean) => void;
  selectClip: (id: number | null) => void;
  setError: (error: string | null) => void;
}

export const useAppStore = create<AppState>((set, get) => ({
  // data
  jobs: [],
  activeJobId: null,
  activeJob: null,
  clips: [],
  events: [],

  // ui
  view: "form",
  sort: "score",
  agentOpen: false,
  selectedClipId: null,
  error: null,

  // ── actions ────────────────────────────────────────────────────────────────

  setJobs: (jobs) => set({ jobs }),

  setActiveJob: (id, job) =>
    set((s) => ({
      activeJobId: id,
      activeJob: job ?? (id === s.activeJobId ? s.activeJob : null),
      // Switching jobs invalidates the selected clip — it doesn't belong here
      selectedClipId: id === s.activeJobId ? s.selectedClipId : null,
    })),

  setClips: (clips) => set({ clips }),

  upsertClip: (clip) =>
    set((s) => ({
      clips: s.clips.map((c) => (c.id === clip.id ? clip : c)),
    })),

  setSort: (sort) => set({ sort }),

  appendEvent: (event) =>
    set((s) => {
      const last = s.events[s.events.length - 1];
      if (last && last.progress === event.progress && last.message === event.message) {
        return s;
      }
      return { events: [...s.events, event] };
    }),

  resetEvents: () => set({ events: [] }),

  setView: (view) => set({ view }),

  toggleAgent: () => set((s) => ({ agentOpen: !s.agentOpen })),

  setAgentOpen: (open) => set({ agentOpen: open }),

  selectClip: (id) => set({ selectedClipId: id }),

  setError: (error) => set({ error }),
}));

// ── Convenience selectors ────────────────────────────────────────────────────

/** Active job's settings for read-only consumers. */
export const useJobSettings = () =>
  useAppStore((s) => s.activeJob?.settings ?? null);

export const useSelectedClip = () =>
  useAppStore((s) => {
    if (s.selectedClipId == null) return null;
    return s.clips.find((c) => c.id === s.selectedClipId) ?? null;
  });

/** Latest progress event (or null when idle). */
export const useLastEvent = () =>
  useAppStore((s) => s.events[s.events.length - 1] ?? null);
