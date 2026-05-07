import type { AssistantTurn } from "./types";
import { ToolCallCard } from "./ToolCallCard";

/**
 * Assistant turn — Quiet Rail style.
 *
 * Vertical gutter rule + role glyph + content stack, with NO surrounding
 * card / border / bg. Two assistant turns back-to-back read as one
 * continuous response because the gutter rule continues. Tool calls appear
 * inline as collapsed rows; the streaming indicator is a thin lavender
 * line that travels along the gutter (no bouncing dots).
 *
 * Reduced motion: the streaming line collapses to a static 50%-opacity
 * stripe so vestibular-sensitive users still see "in flight" without
 * animation.
 */
export function AssistantMessage({ turn }: { turn: AssistantTurn }) {
  return (
    <article className="relative pl-5" aria-label="Assistant message">
      <span
        aria-hidden="true"
        className="absolute left-0 top-1 bottom-0 w-px bg-vc-gutterRule"
      />

      <p className="mb-1 flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.04em] text-vc-accent">
        <span aria-hidden="true">◆</span>
        <span>assistant</span>
      </p>

      {turn.text && (
        <p className="whitespace-pre-wrap text-[14px] leading-[1.65] text-vc-body">
          {turn.text}
        </p>
      )}

      {turn.toolCalls.map((call) => (
        <ToolCallCard key={call.id} call={call} />
      ))}

      {turn.status === "streaming" && (
        <div
          role="status"
          aria-label="Agent is responding"
          className="mt-3 h-px w-16 bg-vc-accent/60 motion-safe:animate-pulse motion-reduce:opacity-50"
        />
      )}

      {turn.status === "error" && turn.error && (
        <p
          role="alert"
          className="mt-3 rounded-md border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-[13px] text-vc-error"
        >
          {turn.error}
        </p>
      )}
    </article>
  );
}
