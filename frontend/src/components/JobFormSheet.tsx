import { useEffect, useRef } from "react";

import { useFocusTrap } from "../hooks/useFocusTrap";

interface Props {
  open: boolean;
  onClose: () => void;
  title?: string;
  children: React.ReactNode;
}

/**
 * Full-screen sheet on phones / centered card on tablets that carries the
 * JobForm on compact viewports — paired with the agent-as-main layout flip.
 *
 * Behavior:
 *   - Esc closes; click on backdrop closes.
 *   - aria-modal + role="dialog"; focus moves into the sheet on open and
 *     restores to the trigger when closing.
 *   - body scroll locked while open.
 *   - prefers-reduced-motion → static fade in/out, no slide animation.
 *
 * Not used on the docked (≥1400px) layout — there the JobForm renders
 * inline in the workspace pane as before.
 */
export function JobFormSheet({ open, onClose, title = "New job", children }: Props) {
  const sheetRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLElement | null>(null);

  useFocusTrap(sheetRef, open);

  // Esc-to-close + body scroll lock while open.
  useEffect(() => {
    if (!open) return;
    triggerRef.current = (document.activeElement as HTMLElement | null) ?? null;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    }
    window.addEventListener("keydown", handleKey);

    // Move focus into the sheet so the close button (or the first form field) gets it.
    const frame = window.requestAnimationFrame(() => {
      const target = sheetRef.current?.querySelector<HTMLElement>(
        "[data-autofocus], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), button:not([disabled])",
      );
      target?.focus();
    });

    return () => {
      window.removeEventListener("keydown", handleKey);
      document.body.style.overflow = prevOverflow;
      window.cancelAnimationFrame(frame);
      // Restore focus to whatever opened us.
      triggerRef.current?.focus?.();
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="job-form-sheet-title"
      className="fixed inset-0 z-50 flex items-stretch justify-center bg-vc-bg/80 backdrop-blur-xs motion-safe:animate-[fadeIn_120ms_ease-out] sm:items-start sm:py-8"
      onMouseDown={(e) => {
        // Backdrop clicks close. Inner clicks bubble through stopPropagation
        // on the sheet itself, so this handler only fires on the backdrop.
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={sheetRef}
        onMouseDown={(e) => e.stopPropagation()}
        className="flex h-full w-full flex-col overflow-hidden border border-vc-borderStrong bg-vc-raised shadow-vc sm:h-auto sm:max-h-[90vh] sm:w-[min(640px,100%-2rem)] sm:rounded-lg"
      >
        <header className="flex shrink-0 items-center justify-between gap-3 border-b border-vc-divider bg-vc-soft/55 px-4 py-3">
          <h2
            id="job-form-sheet-title"
            className="font-display text-subhead font-semibold text-vc-text"
          >
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close new job sheet"
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-vc-border text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
          >
            <span aria-hidden="true">×</span>
          </button>
        </header>

        <div className="min-h-0 flex-1 overflow-auto p-4">
          {children}
        </div>
      </div>
    </div>
  );
}
