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
    <section className="rounded-vc border border-vc-border bg-vc-panel p-5">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h2 className="font-display text-lg font-semibold leading-tight">
            {STATUS_LABEL[status]}
          </h2>
          <p className="mt-1 font-mono text-[0.7rem] text-vc-faint">
            {jobId}
          </p>
        </div>
        <span
          className={`rounded-full px-3 py-1 font-mono text-xs ${
            failing
              ? "bg-vc-error/10 text-vc-error"
              : "bg-vc-progress/10 text-vc-progress"
          }`}
        >
          {progress}%
        </span>
      </div>

      <div className="h-2 overflow-hidden rounded-full bg-vc-soft">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            failing ? "bg-vc-error" : "bg-vc-progress"
          }`}
          style={{ width: `${progress}%` }}
        />
      </div>

      {last?.error && (
        <p className="mt-3 rounded-xl border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-xs text-vc-error">
          {last.error}
        </p>
      )}

      <pre className="mt-4 max-h-40 overflow-auto rounded-xl bg-vc-soft p-3 font-mono text-[0.72rem] leading-6 text-vc-muted">
        {events.length === 0
          ? "Waiting for events…"
          : events.map((e, i) => `[${e.progress.toString().padStart(3, " ")}%] ${e.message}`).join("\n")}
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
