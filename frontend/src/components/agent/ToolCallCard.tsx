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
  const statusTone = call.status === "error"
    ? "border-vc-error/40 bg-vc-error/10 text-vc-error"
    : call.status === "running"
      ? "border-vc-progress/40 bg-vc-progress/10 text-vc-progress"
      : "border-vc-success/40 bg-vc-success/10 text-vc-success";

  return (
    <details className="mt-3 rounded-md border border-vc-border bg-vc-bg/70 px-3 py-2 shadow-vc-flat [&>summary::-webkit-details-marker]:hidden">
      <summary className="flex cursor-pointer select-none flex-wrap items-center justify-between gap-2 font-mono text-[0.72rem] text-vc-muted">
        <span className="min-w-0 truncate">
          <span className="text-vc-faint">tool </span>
          <span className="text-vc-text">{name}</span>
        </span>
        <span className={`shrink-0 rounded-full border px-2 py-0.5 ${statusTone}`}>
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
