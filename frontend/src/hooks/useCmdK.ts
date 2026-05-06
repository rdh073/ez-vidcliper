/**
 * Global ⌘K / Ctrl+K handler — toggles the agent panel.
 *
 * Calls `onToggle()` on Cmd+K (mac) or Ctrl+K (win/linux), unless the user
 * is currently typing in an input/textarea/contenteditable (in which case
 * the keystroke is left for native handling).
 */
import { useEffect } from "react";

export function useCmdK(onToggle: () => void) {
  useEffect(() => {
    function handler(e: KeyboardEvent) {
      const isModifier = e.metaKey || e.ctrlKey;
      if (!isModifier || e.key.toLowerCase() !== "k") return;

      // Skip if user is mid-typing somewhere — they meant a different key combo
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      const editable = target?.isContentEditable;
      if (tag === "input" || tag === "textarea" || editable) {
        // Exception: if the agent composer itself is focused, ⌘K should still
        // close. Composers carry data-agent-composer="true".
        const isComposer = target?.dataset?.agentComposer === "true";
        if (!isComposer) return;
      }

      e.preventDefault();
      onToggle();
    }

    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [onToggle]);
}
