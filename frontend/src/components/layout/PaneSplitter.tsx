/**
 * PaneSplitter — draggable 1px line between two grid tracks.
 *
 * - 6px hit-area (CSS) for easy grabbing without making the line itself thick.
 * - Mouse drag updates a width in the layout store via `onDelta(px)`.
 * - Keyboard `ArrowLeft` / `ArrowRight` resizes by 16px (Cursor convention).
 * - ARIA `role="separator"` + `aria-orientation="vertical"` for screen readers.
 *
 * The component itself doesn't know which pane it borders — caller passes
 * `direction` ("growsLeft" | "growsRight") to indicate whether dragging
 * right grows the LEFT pane (typical: between pipeline/workspace) or the
 * RIGHT pane (between workspace/inspector — there the left pane is the
 * elastic 1fr workspace, so we resize the RIGHT pane).
 */
import { useCallback, useRef, useState } from "react";

interface Props {
  /** ARIA label, e.g. "Resize pipeline pane" */
  label: string;
  /** Current width of the pane being resized (used for ARIA + keyboard). */
  current: number;
  /** Min/max bounds for the pane being resized. */
  min: number;
  max: number;
  /** Called with the NEW absolute width during/after drag. */
  onChange: (px: number) => void;
  /**
   * Drag direction relative to the resized pane:
   * "growsLeft"  — splitter is on the right edge of the resized pane
   *                (dragging right makes it bigger). Pipeline / Inspector.
   * "growsRight" — splitter is on the left edge of the resized pane
   *                (dragging right makes it smaller). Agent.
   */
  direction: "growsLeft" | "growsRight";
}

const STEP = 16;

export function PaneSplitter({ label, current, min, max, onChange, direction }: Props) {
  const [active, setActive] = useState(false);
  const startX = useRef(0);
  const startW = useRef(current);

  // Pointer Events + setPointerCapture: the browser routes ALL pointermove /
  // pointerup events to this element until release, even if the cursor moves
  // off-window or onto an iframe. That's the only reliable way to avoid the
  // "stuck col-resize cursor leaking onto the inspector pane" bug that
  // mousemove-on-window has — when the user releases off-screen, the
  // window-level mouseup may never fire and body.style.cursor would stick.
  const onPointerDown = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      // Only react to primary mouse button / single touch.
      if (e.button !== undefined && e.button !== 0) return;
      e.preventDefault();
      e.currentTarget.setPointerCapture(e.pointerId);
      startX.current = e.clientX;
      startW.current = current;
      setActive(true);
    },
    [current],
  );

  const onPointerMove = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (!active) return;
      const dx = e.clientX - startX.current;
      const signed = direction === "growsLeft" ? dx : -dx;
      onChange(Math.max(min, Math.min(max, startW.current + signed)));
    },
    [active, direction, min, max, onChange],
  );

  const endDrag = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (e.currentTarget.hasPointerCapture(e.pointerId)) {
        e.currentTarget.releasePointerCapture(e.pointerId);
      }
      setActive(false);
    },
    [],
  );

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const sign = e.key === "ArrowRight" ? 1 : -1;
    const signed = direction === "growsLeft" ? sign : -sign;
    onChange(Math.max(min, Math.min(max, current + signed * STEP)));
  };

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={current}
      aria-valuemin={min}
      aria-valuemax={max}
      tabIndex={0}
      data-active={active || undefined}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={endDrag}
      onPointerCancel={endDrag}
      onLostPointerCapture={() => setActive(false)}
      onKeyDown={onKeyDown}
      className="vc-splitter"
    />
  );
}
