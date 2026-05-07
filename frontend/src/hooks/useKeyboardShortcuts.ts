/**
 * Keyboard shortcuts for the 4-pane shell.
 *
 *   ⌘1 / ⌘2 / ⌘3 / ⌘4   focus Pipeline / Workspace / Inspector / Agent
 *   ⌘[ / ⌘]             collapse / expand the last-focused pane
 *   ⌘\                  toggle Inspector visibility (mirrors ⌘K for Agent)
 *
 * The shortcuts skip when the user is typing in an input/textarea/contenteditable
 * unless the agent composer is active (data-agent-composer="true"), which lets
 * users still pop between panes mid-prompt.
 */
import { useEffect, useRef, useCallback } from "react";

import type { PaneId } from "../store/usePaneLayout";

/** RefObject map — App passes one per pane so the hook can focus them. */
export interface PaneRefs {
  pipeline: React.RefObject<HTMLElement | null>;
  workspace: React.RefObject<HTMLElement | null>;
  inspector: React.RefObject<HTMLElement | null>;
  agent: React.RefObject<HTMLElement | null>;
}

interface Options {
  refs: PaneRefs;
  /** Mirror App's pane-collapse setter; receives ('pipeline'|'inspector'|'agent', collapsed). */
  setCollapsed: (pane: PaneId, collapsed: boolean) => void;
  /** Current collapsed-state lookup so ⌘[ ⌘] can toggle the right way. */
  isCollapsed: (pane: PaneId) => boolean;
  /** Toggle Inspector visibility (treated as collapse → strip). */
  toggleInspectorCollapsed: () => void;
}

const PANES_BY_INDEX: Array<keyof PaneRefs> = [
  "pipeline",  // ⌘1
  "workspace", // ⌘2
  "inspector", // ⌘3
  "agent",     // ⌘4
];

export function useKeyboardShortcuts({
  refs,
  setCollapsed,
  isCollapsed,
  toggleInspectorCollapsed,
}: Options) {
  // Track the last collapsible pane the user focused so ⌘[ / ⌘] knows which
  // one to toggle. Workspace can't collapse, so it's not a valid value here.
  const lastFocusedPaneRef = useRef<PaneId | null>(null);

  const focusPane = useCallback((pane: keyof PaneRefs) => {
    const node = refs[pane].current;
    if (!node) return;
    node.focus();
    if (pane !== "workspace") {
      lastFocusedPaneRef.current = pane;
    }
  }, [refs]);

  useEffect(() => {
    function handler(e: KeyboardEvent) {
      const isModifier = e.metaKey || e.ctrlKey;
      if (!isModifier) return;

      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      const editable = target?.isContentEditable;
      const isInsideField = tag === "input" || tag === "textarea" || tag === "select" || editable;
      // The agent composer opts in to receiving these shortcuts so users can
      // still hop panes while drafting.
      const isComposer = target?.dataset?.agentComposer === "true";
      if (isInsideField && !isComposer) return;

      // ⌘1..⌘4 — focus pane
      if (/^[1-4]$/.test(e.key)) {
        const pane = PANES_BY_INDEX[Number(e.key) - 1];
        if (!pane) return;
        e.preventDefault();
        focusPane(pane);
        return;
      }

      // ⌘[ — collapse last-focused collapsible pane
      if (e.key === "[") {
        e.preventDefault();
        const pane = lastFocusedPaneRef.current;
        if (!pane) return;  // no collapsible pane focused yet — no-op
        setCollapsed(pane, true);
        return;
      }

      // ⌘] — expand last-focused collapsible pane
      if (e.key === "]") {
        e.preventDefault();
        const pane = lastFocusedPaneRef.current;
        if (!pane) return;
        setCollapsed(pane, false);
        return;
      }

      // ⌘\ — toggle inspector (peer to ⌘K's agent toggle)
      if (e.key === "\\") {
        e.preventDefault();
        toggleInspectorCollapsed();
        return;
      }
    }

    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [focusPane, setCollapsed, isCollapsed, toggleInspectorCollapsed]);
}
