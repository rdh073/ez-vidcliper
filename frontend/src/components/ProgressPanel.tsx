import type { ProgressEvent } from "../types";

interface ProgressPanelProps {
  jobId: string;
  events: ProgressEvent[];
}

export function ProgressPanel({ jobId, events }: ProgressPanelProps) {
  const last = events[events.length - 1];
  const progress = last?.progress ?? 0;
  const status = last?.status ?? "queued";
  const failing = status === "failed";

  return (
    <section className="rounded-vc border border-vc-border bg-vc-panel p-4 shadow-vc-flat">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <p className="text-[0.68rem] font-semibold uppercase text-vc-faint">Active job</p>
          <h2 className="mt-1 font-display text-lg font-semibold leading-tight">
            {STATUS_LABEL[status]}
          </h2>
          <p className="mt-1 font-mono text-[0.7rem] text-vc-faint">
            {jobId}
          </p>
        </div>
        <span
          className={`rounded-md border px-3 py-1 font-mono text-xs ${
            failing
              ? "border-vc-error/40 bg-vc-error/10 text-vc-error"
              : "border-vc-progress/30 bg-vc-progress/10 text-vc-progress"
          }`}
        >
          {progress}%
        </span>
      </div>

      <div className="h-2 overflow-hidden rounded-md bg-vc-soft">
        <div
          className={`h-full rounded-md transition-all duration-300 ${
            failing ? "bg-vc-error" : "bg-vc-progress"
          }`}
          style={{ width: `${progress}%` }}
        />
      </div>

      {last?.error && (
        <p className="mt-3 rounded-md border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-xs text-vc-error">
          {last.error}
        </p>
      )}

      <pre className="mt-4 max-h-40 overflow-auto rounded-md border border-vc-border bg-vc-soft p-3 font-mono text-[0.72rem] leading-6 text-vc-muted">
        {events.length === 0
          ? "Waiting for events..."
          : events.map((e) => `[${e.progress.toString().padStart(3, " ")}%] ${e.message}`).join("\n")}
      </pre>
    </section>
  );
}

const STATUS_LABEL: Record<ProgressEvent["status"], string> = {
  queued: "Queued",
  processing: "Processing",
  completed: "Completed",
  failed: "Failed",
};
