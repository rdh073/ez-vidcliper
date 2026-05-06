import type { AssistantTurn } from "./types";
import { ToolCallCard } from "./ToolCallCard";
import { StreamingDots } from "./StreamingDots";

/**
 * Assistant turn — plain prose on the panel ground (no balloon, per design rule).
 * Tool cards render inline as collapsible recesses below the prose.
 */
export function AssistantMessage({ turn }: { turn: AssistantTurn }) {
  return (
    <article className="text-[0.875rem] leading-[1.65] text-vc-text">
      {turn.text && (
        <p className="whitespace-pre-wrap">
          {turn.text}
        </p>
      )}

      {turn.toolCalls.map((call) => (
        <ToolCallCard key={call.id} call={call} />
      ))}

      {turn.status === "streaming" && (
        <div className="mt-3">
          <StreamingDots />
        </div>
      )}

      {turn.status === "error" && turn.error && (
        <p className="mt-3 rounded-lg border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-xs text-vc-error">
          {turn.error}
        </p>
      )}
    </article>
  );
}
