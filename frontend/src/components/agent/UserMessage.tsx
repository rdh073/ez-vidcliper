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
  const isCommand = turn.text.trim().startsWith("/");

  return (
    <div className="flex justify-end pl-8" aria-label="Your message">
      <div className="max-w-[88%] sm:max-w-[74%]">
        <p className="mb-1 text-right font-mono text-[10.5px] uppercase tracking-[0.08em] text-vc-faint">
          you
        </p>
        <p className={`whitespace-pre-wrap rounded-md border border-vc-borderStrong/60 bg-vc-raised px-3 py-2 text-left text-[14px] leading-[1.55] text-vc-text shadow-vc-flat ${
          isCommand ? "font-mono text-[13px]" : ""
        }`}>
          {turn.text}
        </p>
      </div>
    </div>
  );
}
