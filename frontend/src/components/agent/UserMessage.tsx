import type { UserTurn } from "./types";

/**
 * User turn — Quiet Rail style.
 *
 * No bubble, no border, no tinted bg. Right-aligned indented column with a
 * tiny "you" caption above the prose. The asymmetry (right-aligned user,
 * left-gutter assistant) is what carries the role distinction now —
 * convergent with Cursor / v0 / Linear chat panes that retired colored
 * chat bubbles in 2024-25.
 */
export function UserMessage({ turn }: { turn: UserTurn }) {
  return (
    <div className="ml-8 flex justify-end" aria-label="Your message">
      <div className="max-w-[88%] text-right">
        <p className="mb-0.5 font-mono text-[11px] uppercase tracking-[0.04em] text-vc-muted">
          you
        </p>
        <p className="whitespace-pre-wrap text-[14px] leading-[1.55] text-vc-text">
          {turn.text}
        </p>
      </div>
    </div>
  );
}
