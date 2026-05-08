import { useEffect, type RefObject } from "react";

/**
 * Trap Tab / Shift+Tab focus inside a container while ``active``.
 *
 * Implements the WAI-ARIA dialog focus-trap pattern: keyboard users
 * cycle through the container's focusables; Tab on the last wraps to
 * the first, Shift+Tab on the first wraps to the last. If focus has
 * somehow escaped (e.g. clicked into the body before the trap mounted),
 * the next Tab redirects back into the container so the user never
 * silently lands on hidden content behind the modal.
 *
 * No-op while ``active`` is false. The keydown listener is attached at
 * window scope (capture phase NOT used) so other window-level handlers
 * (Esc-to-close) keep working unchanged.
 */
export function useFocusTrap(
  containerRef: RefObject<HTMLElement | null>,
  active: boolean,
): void {
  useEffect(() => {
    if (!active) return;

    function handleKey(e: KeyboardEvent) {
      if (e.key !== "Tab") return;
      const container = containerRef.current;
      if (!container) return;

      // Re-query each Tab so dynamically inserted controls (e.g. options
      // appearing as the user types into a combobox) are picked up.
      const focusables = Array.from(
        container.querySelectorAll<HTMLElement>(
          "a[href], button:not([disabled]), textarea:not([disabled]),"
          + " input:not([disabled]), select:not([disabled]),"
          + " [tabindex]:not([tabindex='-1'])",
        ),
      ).filter((el) => !el.hasAttribute("disabled") && el.offsetParent !== null);

      if (focusables.length === 0) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const activeEl = document.activeElement as HTMLElement | null;

      // Focus has escaped the container — pull it back in. Direction
      // mirrors Shift state so users tabbing in either direction don't
      // feel the trap fight them.
      if (!activeEl || !container.contains(activeEl)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
        return;
      }

      if (e.shiftKey && activeEl === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && activeEl === last) {
        e.preventDefault();
        first.focus();
      }
    }

    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [containerRef, active]);
}
