import type { UserTurn } from "./types";

export function UserMessage({ turn }: { turn: UserTurn }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[86%] rounded-md border border-vc-accent/35 bg-vc-accent/15 px-3 py-2 shadow-vc-flat">
        <p className="mb-1 text-right font-mono text-[0.62rem] uppercase text-vc-accent">
          you
        </p>
        <p className="whitespace-pre-wrap text-[0.875rem] leading-[1.55] text-vc-text">
          {turn.text}
        </p>
      </div>
    </div>
  );
}
