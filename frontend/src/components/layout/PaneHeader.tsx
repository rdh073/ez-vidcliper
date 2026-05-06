/**
 * PaneHeader — 32px chyron above each pane's content.
 *
 *   ┌──────────────────────────────────────────────┐
 *   │ LABEL · 3 active        [chip]            ▾ │   ← collapse button
 *   └──────────────────────────────────────────────┘
 *
 * Caller passes a `label` (uppercase letterspaced text), an optional
 * `chip` (e.g. "Clip #2 attached"), and an `onCollapse` handler that
 * toggles the pane to its 36px strip variant.
 */
import { ReactNode } from "react";

interface Props {
  label: string;
  chip?: ReactNode;
  /** When provided, renders a collapse button at the right edge. */
  onCollapse?: () => void;
  /** Optional extra controls before the collapse button. */
  actions?: ReactNode;
}

export function PaneHeader({ label, chip, onCollapse, actions }: Props) {
  return (
    <div className="vc-pane-header">
      <span className="truncate">{label}</span>
      <div className="flex items-center gap-2">
        {chip && (
          <span className="rounded-sm bg-vc-accent/15 px-1.5 py-0.5 font-mono text-[0.6rem] tracking-[0.12em] text-vc-accent">
            {chip}
          </span>
        )}
        {actions}
        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            aria-label={`Collapse ${label}`}
            title="Collapse pane (⌘[)"
            className="grid h-5 w-5 place-items-center rounded text-vc-faint transition hover:bg-vc-raised hover:text-vc-text"
          >
            <span aria-hidden className="text-[0.7rem]">‹</span>
          </button>
        )}
      </div>
    </div>
  );
}
