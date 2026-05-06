import type { ToolCall } from "./types";

/**
 * Recessed mono card, one per tool call.
 * Tool name, status, latency, and cost stay visible.
 */
export function ToolCallCard({ call }: { call: ToolCall }) {
  const status = statusLabel(call);
  const name = call.name || "unknown_tool";
  const latencyMs = typeof call.latencyMs === "number" && Number.isFinite(call.latencyMs)
    ? call.latencyMs
    : undefined;
  const costUsd = typeof call.costUsd === "number" && Number.isFinite(call.costUsd)
    ? call.costUsd
    : undefined;
  return (
    <details className="mt-3 rounded-md border border-vc-border bg-vc-bg px-3 py-2 [&>summary::-webkit-details-marker]:hidden">
      <summary className="flex cursor-pointer select-none flex-wrap items-center justify-between gap-2 font-mono text-[0.72rem] text-vc-muted">
        <span className="min-w-0 truncate">
          <span className="text-vc-faint">tool </span>
          <span className="text-vc-text">{name}</span>
        </span>
        <span className="shrink-0 text-vc-faint">
          {status}
          {latencyMs !== undefined && `, ${latencyMs}ms`}
          {costUsd !== undefined && `, $${costUsd.toFixed(5)}`}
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
      <p className="mb-1 font-mono text-[0.6rem] uppercase text-vc-faint">
        {label}
      </p>
      <pre className="overflow-x-auto rounded-md bg-vc-soft px-3 py-2 font-mono text-vc-muted">
        {body}
      </pre>
    </div>
  );
}

function statusLabel(call: ToolCall): string {
  if (call.status === "running") return "running";
  if (call.status === "error") return "error";
  return "done";
}
