/**
 * PipelineSidebar: left column.
 *
 * Top section: pipeline stage list with status indicators (pending / active /
 * done / failed), driven by the SSE event stream.
 * Bottom section: collapsible job history.
 */
import { useMemo, useState } from "react";

import { useAppStore } from "../store/useAppStore";
import { deriveStages, type StageItem } from "../lib/pipeline-stages";
import type { Job } from "../types";

interface Props {
  onSelectJob: (id: string) => void;
}

export function PipelineSidebar({ onSelectJob }: Props) {
  const events = useAppStore((s) => s.events);
  const jobs = useAppStore((s) => s.jobs);
  const activeJobId = useAppStore((s) => s.activeJobId);
  const view = useAppStore((s) => s.view);

  const stages = useMemo(() => deriveStages(events), [events]);
  const showStages = view === "running" && activeJobId !== null;
  const doneCount = stages.filter((stage) => stage.status === "done").length;
  const activeStage = stages.find((stage) => stage.status === "active");

  return (
    <aside className="flex h-full flex-col gap-3 p-3">
      <section className="vc-control-panel rounded-vc p-3">
        <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
          Operation
        </p>
        <div className="mt-3 grid grid-cols-2 gap-2">
          <MiniStat label="Jobs" value={jobs.length.toString()} />
          <MiniStat label="Stages" value={`${doneCount}/${stages.length}`} />
        </div>
        <p className="mt-3 truncate text-xs text-vc-muted">
          {activeStage ? activeStage.message || activeStage.label : showStages ? "Pipeline is running" : "Select or launch a job"}
        </p>
      </section>

      {showStages && (
        <section className="vc-control-panel overflow-hidden rounded-vc">
          <div className="border-b border-vc-divider px-3 py-2">
            <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
              Pipeline
            </p>
          </div>
          <ol className="space-y-1">
            {stages.map((s, i) => (
              <StageRow key={s.id} stage={s} index={i + 1} />
            ))}
          </ol>
        </section>
      )}

      <JobHistorySection
        jobs={jobs}
        activeJobId={activeJobId}
        onSelect={onSelectJob}
        compact={showStages}
      />
    </aside>
  );
}

// Stage row

function StageRow({ stage, index }: { stage: StageItem; index: number }) {
  const dot = STATUS_DOT[stage.status];
  const text = STATUS_TEXT[stage.status];
  const rail = STATUS_RAIL[stage.status];

  return (
    <li
      className={`flex items-start gap-2.5 border-l-2 px-3 py-2 ${rail}`}
    >
      <span
        className="mt-1.5 flex h-2 w-2 shrink-0 items-center justify-center"
        aria-hidden="true"
      >
        <span className={`block h-2 w-2 rounded-full ${dot}`} />
      </span>
      <div className="min-w-0 flex-1">
        <p className={`text-xs leading-tight ${text}`}>
          <span className="mr-1.5 font-mono text-[0.65rem] text-vc-faint">{index}</span>
          {stage.label}
        </p>
        {stage.message && stage.status === "active" && (
          <p className="mt-1 truncate font-mono text-[0.66rem] text-vc-faint">
            {stage.message}
          </p>
        )}
      </div>
    </li>
  );
}

const STATUS_DOT: Record<StageItem["status"], string> = {
  pending: "bg-vc-faint/40",
  active: "bg-vc-progress motion-safe:animate-pulse",
  done: "bg-vc-success",
  failed: "bg-vc-error",
};

const STATUS_TEXT: Record<StageItem["status"], string> = {
  pending: "text-vc-faint",
  active: "text-vc-text font-medium",
  done: "text-vc-muted",
  failed: "text-vc-error",
};

const STATUS_RAIL: Record<StageItem["status"], string> = {
  pending: "border-transparent",
  active: "border-vc-progress bg-vc-progress/10",
  done: "border-vc-success/60",
  failed: "border-vc-error bg-vc-error/10",
};

function MiniStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-vc-border bg-vc-soft px-2.5 py-2">
      <p className="font-mono text-[0.58rem] uppercase text-vc-faint">{label}</p>
      <p className="mt-0.5 font-mono text-sm text-vc-text">{value}</p>
    </div>
  );
}

// Job history

const JOB_STATUS_COLOR: Record<Job["status"], string> = {
  queued: "text-vc-faint",
  processing: "text-vc-progress",
  completed: "text-vc-success",
  failed: "text-vc-error",
};

const JOB_STATUS_BORDER: Record<Job["status"], string> = {
  queued: "border-l-vc-faint/50",
  processing: "border-l-vc-progress",
  completed: "border-l-vc-success",
  failed: "border-l-vc-error",
};

function JobHistorySection({
  jobs,
  activeJobId,
  onSelect,
  compact,
}: {
  jobs: Job[];
  activeJobId: string | null;
  onSelect: (id: string) => void;
  compact: boolean;
}) {
  const [open, setOpen] = useState(!compact);
  const [query, setQuery] = useState("");
  const filteredJobs = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return jobs;
    return jobs.filter((job) =>
      job.id.toLowerCase().includes(q)
      || job.source.toLowerCase().includes(q)
      || job.status.toLowerCase().includes(q),
    );
  }, [jobs, query]);

  return (
    <section className="vc-control-panel flex min-h-0 flex-1 flex-col overflow-hidden rounded-vc">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between border-b border-vc-divider px-3 py-2 font-mono text-[0.65rem] font-semibold uppercase text-vc-faint transition-colors hover:text-vc-text"
      >
        <span>Job history ({jobs.length})</span>
        <span className="font-sans text-[0.68rem] normal-case text-vc-muted">
          {open ? "Hide" : "Show"}
        </span>
      </button>

      {open && (
        <div className="flex min-h-0 flex-1 flex-col p-2">
          {jobs.length > 3 && (
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Filter jobs"
              aria-label="Filter job history"
              className="mb-2 rounded-md border border-vc-border bg-vc-bg/55 px-3 py-2 text-xs outline-none transition-colors placeholder:text-vc-faint focus:border-vc-accent"
            />
          )}
          {jobs.length === 0 && <p className="px-1 py-2 text-xs text-vc-muted">No jobs yet.</p>}
          {jobs.length > 0 && filteredJobs.length === 0 && (
            <p className="px-1 py-2 text-xs text-vc-muted">No matching jobs.</p>
          )}
          <ol className="min-h-0 flex-1 space-y-1.5 overflow-auto text-sm">
            {filteredJobs.map((j) => {
              const active = j.id === activeJobId;
              return (
                <li key={j.id}>
                  <button
                    type="button"
                    onClick={() => onSelect(j.id)}
                    className={`group w-full rounded-md border border-l-2 px-3 py-2 text-left transition-colors ${
                      active
                        ? "border-vc-accent/40 bg-vc-accent/10"
                        : `border-transparent bg-vc-soft/75 hover:border-vc-borderStrong ${JOB_STATUS_BORDER[j.status]}`
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-mono text-[0.7rem] text-vc-muted">
                        {j.id.slice(0, 10)}
                      </span>
                      <span className={`text-[0.62rem] uppercase ${JOB_STATUS_COLOR[j.status]}`}>
                        {j.status}
                      </span>
                    </div>
                    <p className="mt-1 truncate text-xs text-vc-text">{j.source}</p>
                    <p className="mt-0.5 font-mono text-[0.62rem] text-vc-faint">
                      {j.clip_count ?? 0} clips, {j.progress}%
                    </p>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
      )}
    </section>
  );
}
