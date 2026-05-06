/**
 * PaneStrip — 36px wide collapsed-pane affordance.
 *
 * When a pane is collapsed, the grid track shrinks from its full width to
 * 36px. This component fills that 36px with a vertical-rotated label that
 * acts as a click target to re-expand the pane.
 *
 *   ┌──┐
 *   │ P│
 *   │ I│
 *   │ P│
 *   │ E│
 *   │ L│
 *   │ I│
 *   │ N│
 *   │ E│
 *   └──┘
 */
interface Props {
  label: string;
  onExpand: () => void;
}

export function PaneStrip({ label, onExpand }: Props) {
  return (
    <button
      type="button"
      onClick={onExpand}
      aria-label={`Expand ${label}`}
      title={`Expand ${label} (⌘])`}
      className="vc-pane-strip"
    >
      <span>{label}</span>
    </button>
  );
}
