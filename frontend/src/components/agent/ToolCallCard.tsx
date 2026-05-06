import type { ToolCall } from "./types";

/**
 * Recessed mono card — one per tool call, collapsed by default.
 * Per design system: tool name · latency · cost always visible (no hidden side-effects).
 */
export function ToolCallCard({ call }: { call: ToolCall }) {
  const status = statusLabel(call);
  return (
    <details className="mt-3 rounded-xl border border-vc-border bg-vc-bg px-3 py-2">
      <summary className="cursor-pointer select-none font-mono text-[0.72rem] text-vc-muted">
        <span className="text-vc-faint">▶ tool · </span>
        <span className="text-vc-text">{call.name}</span>
        <span className="text-vc-faint">
          {" · "}{status}
          {call.latencyMs !== undefined && ` · ${call.latencyMs}ms`}
          {call.costUsd !== undefined && ` · $${call.costUsd.toFixed(5)}`}
        </span>
      </summary>

      <div className="mt-2 space-y-2 text-[0.72rem]">
        {call.argsJson && (
          <Block label="args" body={call.argsJson} />
        )}
        {call.resultJson && call.status === "done" && (
          <Block label="result" body={call.resultJson} />
        )}
        {call.error && (
          <p className="rounded-lg border border-vc-error/40 bg-vc-error/10 p-2 font-mono text-vc-error">
            {call.error}
          </p>
        )}
      </div>
    </details>
  );
}

function Block({ label, body }: { label: string; body: string }) {
  return (
    <div>
      <p className="mb-1 font-mono text-[0.6rem] uppercase tracking-[0.18em] text-vc-faint">
        {label}
      </p>
      <pre className="overflow-x-auto rounded-md bg-vc-soft px-3 py-2 font-mono text-vc-muted">
        {body}
      </pre>
    </div>
  );
}

function statusLabel(call: ToolCall): string {
  if (call.status === "running") return "running…";
  if (call.status === "error") return "✗ error";
  return "✓";
}
