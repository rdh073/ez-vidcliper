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
interface Props {
  turn: AssistantTurn;
  onDeferredToolDecision?: (
    toolCallId: string,
    action: "approve" | "deny",
    message?: string,
  ) => void;
}

export function AssistantMessage({ turn, onDeferredToolDecision }: Props) {
  return (
    <article className="grid grid-cols-[18px_minmax(0,1fr)] gap-3" aria-label="Assistant message">
      <div className="relative flex justify-center pt-2" aria-hidden="true">
        <span className="absolute bottom-0 top-5 w-px bg-vc-gutterRule" />
        <span className={`relative z-10 h-2 w-2 rounded-full ${
          turn.status === "error"
            ? "bg-vc-error"
            : turn.status === "streaming"
              ? "bg-vc-accent motion-safe:animate-pulse"
              : "bg-vc-accent"
        }`} />
      </div>

      <div className="min-w-0 rounded-md border border-vc-border/70 bg-vc-panel/75 px-3 py-2.5 shadow-vc-flat">
        <p className="mb-1.5 flex items-center gap-1.5 font-mono text-[10.5px] uppercase tracking-[0.08em] text-vc-accent">
          <span>assistant</span>
          {turn.toolCalls.length > 0 && (
            <span className="rounded-sm bg-vc-accentSoft px-1.5 py-0.5 text-vc-muted">
              {turn.toolCalls.length} tool{turn.toolCalls.length === 1 ? "" : "s"}
            </span>
          )}
        </p>

        {turn.text && (
          <p className="whitespace-pre-wrap break-words text-[14px] leading-[1.65] text-vc-body [overflow-wrap:anywhere]">
            {turn.text}
          </p>
        )}

        {turn.toolCalls.map((call) => (
          <ToolCallCard
            key={call.id}
            call={call}
            onDeferredToolDecision={onDeferredToolDecision}
          />
        ))}

        {turn.status === "streaming" && (
          <div
            role="status"
            aria-label="Agent is responding"
            className="mt-3 h-px w-20 bg-vc-accent/60 motion-safe:animate-pulse motion-reduce:opacity-50"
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
      </div>
    </article>
  );
}
