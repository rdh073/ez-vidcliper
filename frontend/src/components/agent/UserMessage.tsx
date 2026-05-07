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
        <p className={`whitespace-pre-wrap break-words rounded-md border border-vc-borderStrong/60 bg-vc-raised px-3 py-2 text-left text-[14px] leading-[1.55] text-vc-text shadow-vc-flat [overflow-wrap:anywhere] ${
          isCommand ? "font-mono text-[13px]" : ""
        }`}>
          {turn.text}
        </p>
        {turn.attachments && turn.attachments.length > 0 && (
          <div className="mt-1.5 flex flex-wrap justify-end gap-1.5">
            {turn.attachments.map((item) => (
              <span
                key={item.id}
                className="inline-flex max-w-full items-center gap-1.5 rounded-sm border border-vc-border bg-vc-soft px-2 py-1 font-mono text-[10.5px] text-vc-muted"
                title={item.filename}
              >
                <span className="uppercase text-vc-progress">{item.kind}</span>
                <span className="truncate">{item.filename}</span>
              </span>
            ))}
          </div>
        )}
        {turn.contextAttachments && turn.contextAttachments.length > 0 && (
          <div className="mt-1.5 flex flex-wrap justify-end gap-1.5">
            {turn.contextAttachments.map((item) => (
              <span
                key={item.id}
                className="inline-flex max-w-full items-center gap-1.5 rounded-sm border border-vc-border bg-vc-soft px-2 py-1 font-mono text-[10.5px] text-vc-muted"
                title={item.title}
              >
                <span className="uppercase text-vc-accent">{item.kind}</span>
                <span className="truncate">{item.title}</span>
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
