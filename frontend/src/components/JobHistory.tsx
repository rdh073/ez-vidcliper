import type { Job } from "../types";

interface JobHistoryProps {
  jobs: Job[];
  activeId: string | null;
  onSelect: (id: string) => void;
}

const STATUS_COLOR: Record<Job["status"], string> = {
  queued: "text-vc-faint",
  processing: "text-vc-progress",
  completed: "text-vc-success",
  failed: "text-vc-error",
};

export function JobHistory({ jobs, activeId, onSelect }: JobHistoryProps) {
  return (
    <aside className="rounded-vc border border-vc-border bg-vc-panel p-4">
      <p className="mb-3 text-[0.65rem] font-semibold uppercase tracking-[0.18em] text-vc-faint">
        Job history
      </p>

      {jobs.length === 0 && (
        <p className="text-xs text-vc-muted">No jobs yet.</p>
      )}

      <ol className="space-y-1.5 text-sm">
        {jobs.map((j) => {
          const active = j.id === activeId;
          return (
            <li key={j.id}>
              <button
                type="button"
                onClick={() => onSelect(j.id)}
                className={`group w-full rounded-lg border px-3 py-2 text-left transition ${
                  active
                    ? "border-vc-accent/40 bg-vc-accent/10"
                    : "border-transparent bg-vc-soft hover:border-vc-borderStrong"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-mono text-[0.7rem] text-vc-muted">
                    {j.id.slice(0, 10)}
                  </span>
                  <span className={`text-[0.65rem] uppercase ${STATUS_COLOR[j.status]}`}>
                    {j.status}
                  </span>
                </div>
                <p className="mt-1 truncate text-xs text-vc-text">{j.source}</p>
                <p className="mt-0.5 text-[0.65rem] text-vc-faint">
                  {j.clip_count ?? 0} clips · {j.progress}%
                </p>
              </button>
            </li>
          );
        })}
      </ol>
    </aside>
  );
}
