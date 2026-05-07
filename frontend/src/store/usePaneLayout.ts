/**
 * Pane layout store — Cursor-style 4-pane geometry, persisted to localStorage.
 *
 * Owns:
 *   - widths in px for the 3 outer panes (Workspace is always 1fr)
 *   - collapsed flag per outer pane → render a 36px strip instead
 *   - agentVisible (whether the agent gets a column at all)
 *   - agentFullscreen (whether the agent overlays the whole app)
 *
 * Each width is clamped to a per-pane min/max on every set so resize never
 * pushes a pane below readability or above usefulness.
 */
import { create } from "zustand";
import { persist } from "zustand/middleware";

export const PANE_BOUNDS = {
  pipeline:  { min: 200, max: 320, default: 240 },
  inspector: { min: 260, max: 400, default: 300 },
  agent:     { min: 300, max: 340, default: 340 },
} as const;

export type PaneId = "pipeline" | "inspector" | "agent";

interface PaneState {
  pipelineW: number;
  inspectorW: number;
  agentW: number;
  pipelineCollapsed: boolean;
  inspectorCollapsed: boolean;
  agentCollapsed: boolean;
  agentVisible: boolean;
  agentFullscreen: boolean;

  setWidth: (pane: PaneId, px: number) => void;
  toggleCollapsed: (pane: PaneId) => void;
  setCollapsed: (pane: PaneId, collapsed: boolean) => void;
  setAgentVisible: (visible: boolean) => void;
  toggleAgentFullscreen: () => void;
  resetLayout: () => void;
}

function clamp(pane: PaneId, px: number): number {
  const b = PANE_BOUNDS[pane];
  return Math.max(b.min, Math.min(b.max, Math.round(px)));
}

export const usePaneLayout = create<PaneState>()(
  persist(
    (set) => ({
      pipelineW: PANE_BOUNDS.pipeline.default,
      inspectorW: PANE_BOUNDS.inspector.default,
      agentW: PANE_BOUNDS.agent.default,
      pipelineCollapsed: false,
      inspectorCollapsed: false,
      agentCollapsed: false,
      // Agent pane is visible by default — Cursor convention. User can hide
      // it via the pane header's collapse button (collapses to strip) or by
      // dragging it closed.
      agentVisible: true,
      agentFullscreen: false,

      setWidth: (pane, px) =>
        set((s) => {
          const v = clamp(pane, px);
          if (pane === "pipeline") return { ...s, pipelineW: v };
          if (pane === "inspector") return { ...s, inspectorW: v };
          return { ...s, agentW: v };
        }),

      toggleCollapsed: (pane) =>
        set((s) => {
          if (pane === "pipeline") return { ...s, pipelineCollapsed: !s.pipelineCollapsed };
          if (pane === "inspector") return { ...s, inspectorCollapsed: !s.inspectorCollapsed };
          const collapsed = !s.agentCollapsed;
          return {
            ...s,
            agentCollapsed: collapsed,
            agentFullscreen: collapsed ? false : s.agentFullscreen,
          };
        }),

      setCollapsed: (pane, collapsed) =>
        set((s) => {
          if (pane === "pipeline") return { ...s, pipelineCollapsed: collapsed };
          if (pane === "inspector") return { ...s, inspectorCollapsed: collapsed };
          return {
            ...s,
            agentCollapsed: collapsed,
            agentFullscreen: collapsed ? false : s.agentFullscreen,
          };
        }),

      setAgentVisible: (visible) =>
        set((s) => ({
          ...s,
          agentVisible: visible,
          agentFullscreen: visible ? s.agentFullscreen : false,
        })),

      toggleAgentFullscreen: () =>
        set((s) => {
          const fullscreen = !s.agentFullscreen;
          return {
            ...s,
            agentVisible: true,
            agentCollapsed: fullscreen ? false : s.agentCollapsed,
            agentFullscreen: fullscreen,
          };
        }),

      resetLayout: () =>
        set({
          pipelineW: PANE_BOUNDS.pipeline.default,
          inspectorW: PANE_BOUNDS.inspector.default,
          agentW: PANE_BOUNDS.agent.default,
          pipelineCollapsed: false,
          inspectorCollapsed: false,
          agentCollapsed: false,
          agentVisible: true,
          agentFullscreen: false,
        }),
    }),
    {
      name: "vc.layout",
      // Bump on any PANE_BOUNDS change so older snapshots get re-clamped.
      version: 5,
      // Re-clamp persisted widths on load. Catches the case where we
      // tighten min/max bounds in code and a returning user has stale
      // out-of-range values in localStorage.
      migrate: (persisted: unknown, _version: number) => {
        if (!persisted || typeof persisted !== "object") return persisted;
        const p = persisted as Partial<PaneState>;
        return {
          ...p,
          pipelineW: clamp("pipeline", p.pipelineW ?? PANE_BOUNDS.pipeline.default),
          inspectorW: clamp("inspector", p.inspectorW ?? PANE_BOUNDS.inspector.default),
          agentW: clamp("agent", p.agentW ?? PANE_BOUNDS.agent.default),
          agentFullscreen: false,
        };
      },
    },
  ),
);

/** Compute the grid-template-columns string from current state.
 *  Returns a string ready to pass to `style={{ gridTemplateColumns: … }}`. */
export function buildGridTemplate(s: {
  pipelineW: number;
  inspectorW: number;
  agentW: number;
  pipelineCollapsed: boolean;
  inspectorCollapsed: boolean;
  agentCollapsed: boolean;
  agentVisible: boolean;
}): string {
  const STRIP = "36px";
  const SPLIT = "6px";

  const pipe = s.pipelineCollapsed ? STRIP : `${s.pipelineW}px`;
  const insp = s.inspectorCollapsed ? STRIP : `${s.inspectorW}px`;

  // Agent column only included when visible AND not collapsed-to-strip
  if (!s.agentVisible) {
    return `${pipe} ${SPLIT} minmax(0,1fr) ${SPLIT} ${insp}`;
  }
  const agent = s.agentCollapsed ? STRIP : `${s.agentW}px`;
  return `${pipe} ${SPLIT} minmax(0,1fr) ${SPLIT} ${insp} ${SPLIT} ${agent}`;
}
