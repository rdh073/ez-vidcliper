import { useMemo } from "react";

import { useAppStore, useLastEvent } from "../store/useAppStore";

export function StatusBar() {
  const activeJobId = useAppStore((s) => s.activeJobId);
  const activeJob = useAppStore((s) => s.activeJob);
  const clips = useAppStore((s) => s.clips);
  const jobs = useAppStore((s) => s.jobs);
  const selectedClipId = useAppStore((s) => s.selectedClipId);
  const lastEvent = useLastEvent();

  const activeCount = useMemo(
    () => jobs.filter((job) => job.status === "queued" || job.status === "processing").length,
    [jobs],
  );

  const status = lastEvent?.status ?? activeJob?.status ?? "idle";
  const elapsed = activeJob?.created_at ? formatElapsed(activeJob.created_at) : "no active job";

  return (
    <footer className="flex h-7 shrink-0 items-center justify-between gap-4 border-t border-vc-divider bg-vc-paneHeader px-3 font-mono text-[0.65rem] text-vc-faint">
      <div className="flex min-w-0 items-center gap-3">
        <span className="flex items-center gap-1.5" title="Backend connection state">
          <span className="relative flex h-1.5 w-1.5 rounded-full bg-vc-success text-vc-success vc-status-dot" />
          local api
        </span>
        <span className="hidden min-w-0 truncate sm:inline" title={activeJobId ?? undefined}>
          job {activeJobId ? activeJobId.slice(0, 8) : "none"}
        </span>
        <span className="hidden md:inline">status {status}</span>
      </div>

      <div className="flex shrink-0 items-center gap-3">
        <span title="Active or queued jobs">{activeCount} active</span>
        <span title="Loaded clips">{clips.length} clips</span>
        <span title="Selected clip">{selectedClipId ? `clip ${selectedClipId}` : "no clip"}</span>
        <span className="hidden lg:inline" title="Elapsed time since job creation">
          {elapsed}
        </span>
      </div>
    </footer>
  );
}

function formatElapsed(createdAt: string): string {
  const started = Date.parse(createdAt);
  if (!Number.isFinite(started)) return "elapsed unknown";
  const seconds = Math.max(0, Math.floor((Date.now() - started) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ${seconds % 60}s`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ${minutes % 60}m`;
}
