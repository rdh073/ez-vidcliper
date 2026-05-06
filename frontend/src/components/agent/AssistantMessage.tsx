import type { AssistantTurn } from "./types";
import { ToolCallCard } from "./ToolCallCard";
import { StreamingDots } from "./StreamingDots";

export function AssistantMessage({ turn }: { turn: AssistantTurn }) {
  return (
    <article className="flex justify-start">
      <div className="max-w-[92%] rounded-md border border-vc-border bg-vc-soft/75 px-3 py-2 shadow-vc-flat">
        <p className="mb-1 font-mono text-[0.62rem] uppercase text-vc-faint">
          assistant
        </p>

        {turn.text && (
          <p className="whitespace-pre-wrap text-[0.875rem] leading-[1.65] text-vc-text">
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
          <p className="mt-3 rounded-md border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-xs text-vc-error">
            {turn.error}
          </p>
        )}
      </div>
    </article>
  );
}
