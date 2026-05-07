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
  const recent = events.slice(-8).reverse();
  const clampedProgress = Math.max(0, Math.min(100, progress));

  return (
    <section className="vc-control-panel overflow-hidden rounded-vc">
      <div className="border-b border-vc-divider p-4">
        <div className="mb-4 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
              Active job
            </p>
            <h2 className="mt-1 font-display text-heading font-semibold leading-tight text-vc-text">
              {STATUS_LABEL[status]}
            </h2>
            <p className="mt-1 truncate font-mono text-[0.7rem] text-vc-faint">
              {jobId}
            </p>
          </div>
          <StatusChip status={status} progress={clampedProgress} />
        </div>

        <div className="h-2 overflow-hidden rounded-full bg-vc-bg">
          <div
            className={`h-full rounded-full transition-[width] duration-300 ${
              failing ? "bg-vc-error" : "bg-vc-progress"
            }`}
            style={{ width: `${clampedProgress}%` }}
          />
        </div>

        {last?.error && (
          <p className="mt-3 rounded-md border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-xs text-vc-error">
            {last.error}
          </p>
        )}
      </div>

      <div className="grid gap-0 lg:grid-cols-[220px_minmax(0,1fr)]">
        <aside className="border-b border-vc-divider bg-vc-soft/50 p-4 lg:border-b-0 lg:border-r">
          <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
            Runtime
          </p>
          <dl className="mt-3 space-y-2 text-xs">
            <RuntimeRow label="Events" value={events.length.toString()} />
            <RuntimeRow label="Latest" value={last ? shortTime(last.updated_at) : "waiting"} />
            <RuntimeRow label="State" value={status} />
          </dl>
        </aside>

        <div>
          <div className="border-b border-vc-divider px-4 py-3">
            <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
              Event timeline
            </p>
          </div>
          {recent.length === 0 ? (
            <p className="p-4 text-sm text-vc-muted">Waiting for pipeline events.</p>
          ) : (
            <ol className="divide-y divide-vc-divider">
              {recent.map((event) => (
                <li key={event.id} className="grid grid-cols-[48px_minmax(0,1fr)] gap-3 px-4 py-3">
                  <span className="font-mono text-[0.68rem] text-vc-faint">
                    {event.progress.toString().padStart(3, " ")}%
                  </span>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 rounded-full ${event.status === "failed" ? "bg-vc-error" : event.status === "completed" ? "bg-vc-success" : "bg-vc-progress"}`}
                        aria-hidden="true"
                      />
                      <p className="truncate text-sm text-vc-text">{event.message}</p>
                    </div>
                    <p className="mt-1 font-mono text-[0.65rem] text-vc-faint">
                      {shortTime(event.updated_at)}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>
    </section>
  );
}

const STATUS_LABEL: Record<ProgressEvent["status"], string> = {
  queued: "Queued",
  processing: "Processing",
  completed: "Completed",
  failed: "Failed",
};

function StatusChip({ status, progress }: { status: ProgressEvent["status"]; progress: number }) {
  const color = status === "failed"
    ? "border-vc-error/40 bg-vc-error/10 text-vc-error"
    : status === "completed"
      ? "border-vc-success/40 bg-vc-success/10 text-vc-success"
      : "border-vc-progress/40 bg-vc-progress/10 text-vc-progress";

  return (
    <span className={`shrink-0 rounded-md border px-3 py-1 font-mono text-xs ${color}`}>
      {progress}%
    </span>
  );
}

function RuntimeRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-vc-divider pb-2">
      <dt className="text-vc-faint">{label}</dt>
      <dd className="truncate font-mono text-vc-text">{value}</dd>
    </div>
  );
}

function shortTime(value?: string): string {
  if (!value) return "n/a";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "n/a";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
