import type { UserTurn } from "./types";

/**
 * User turn — left-rule + soft inset (no chat balloon).
 * Per design system: mark turn ownership minimally.
 */
export function UserMessage({ turn }: { turn: UserTurn }) {
  return (
    <div className="border-l-2 border-vc-accent/40 bg-vc-soft px-3 py-2">
      <p className="mb-1 font-mono text-[0.62rem] uppercase tracking-[0.18em] text-vc-faint">
        you
      </p>
      <p className="whitespace-pre-wrap text-[0.875rem] leading-[1.55] text-vc-text">
        {turn.text}
      </p>
    </div>
  );
}
