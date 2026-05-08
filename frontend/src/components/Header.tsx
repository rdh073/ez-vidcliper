import { useMemo } from "react";

import { useAppStore, useLastEvent } from "../store/useAppStore";
import type { ThemeMode } from "../hooks/useThemeMode";
import { JobStatusPill, type StatusKind } from "./JobStatusPill";

interface HeaderProps {
  theme: ThemeMode;
  onToggleTheme: () => void;
  onNewJob: () => void;
  onOpenSettings: () => void;
}

export function Header({ theme, onToggleTheme, onNewJob, onOpenSettings }: HeaderProps) {
  const jobs = useAppStore((s) => s.jobs);
  const activeJob = useAppStore((s) => s.activeJob);
  const clips = useAppStore((s) => s.clips);
  const lastEvent = useLastEvent();
  const counts = useMemo(
    () => ({
      running: jobs.filter((job) => job.status === "processing" || job.status === "queued").length,
      completed: jobs.filter((job) => job.status === "completed").length,
      failed: jobs.filter((job) => job.status === "failed").length,
    }),
    [jobs],
  );
  const status = lastEvent?.status ?? activeJob?.status;  // undefined when idle
  const progress = lastEvent?.progress ?? activeJob?.progress ?? 0;

  return (
    <header className="flex shrink-0 items-center justify-between gap-4 border-b border-vc-divider bg-vc-paneHeader px-5 py-3">
      <div className="flex min-w-0 items-center gap-4">
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-md border border-vc-border bg-vc-soft font-mono text-sm font-semibold text-vc-accent shadow-vc-flat">
          VC
        </div>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="font-display text-subhead font-semibold leading-tight text-vc-text">
              VidCliper{" "}
              <span className="font-serif text-[1.05em] italic font-normal text-vc-accent">
                Control
              </span>
            </h1>
            {status ? (
              <JobStatusPill status={status as StatusKind} size="xs" />
            ) : (
              <span
                role="status"
                aria-label="Status: idle"
                className="inline-flex items-center gap-1.5 rounded-full border border-vc-border bg-transparent px-2 py-0.5 text-caption font-medium text-vc-muted"
              >
                <svg aria-hidden width="10" height="10" viewBox="0 0 10 10" fill="none">
                  <circle cx="5" cy="5" r="1.5" fill="currentColor" />
                </svg>
                idle
              </span>
            )}
          </div>
          <p className="mt-0.5 truncate text-xs text-vc-muted">
            Pipeline launch, review queue, inspector, and agent controls.
          </p>
        </div>
      </div>
      <div className="hidden items-center gap-2 xl:flex">
        <Metric label="Running" value={counts.running} tone="text-vc-progress" />
        <Metric label="Complete" value={counts.completed} tone="text-vc-success" />
        <Metric label="Failed" value={counts.failed} tone="text-vc-error" />
        <Metric label="Clips" value={clips.length} tone="text-vc-score" />
        <div className="h-8 w-px bg-vc-divider" />
        <div className="min-w-24 rounded-md border border-vc-border bg-vc-soft px-3 py-1.5">
          <div className="mb-1 flex items-center justify-between gap-2 font-mono text-[0.6rem] uppercase text-vc-faint">
            <span>Progress</span>
            <span>{progress}%</span>
          </div>
          <div className="h-1 overflow-hidden rounded-full bg-vc-bg">
            <div
              className="h-full rounded-full bg-vc-accent"
              style={{ width: `${Math.max(0, Math.min(100, progress))}%` }}
            />
          </div>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <span className="hidden rounded-md border border-vc-border bg-vc-soft px-2 py-1 font-mono text-[0.65rem] text-vc-faint lg:inline-flex">
          Cmd/Ctrl K
        </span>
        <button
          type="button"
          onClick={onToggleTheme}
          aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
          title={theme === "light" ? "Switch to dark theme" : "Switch to soft light theme"}
          className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-vc-border text-vc-muted transition hover:border-vc-borderStrong hover:bg-vc-soft hover:text-vc-text"
        >
          {theme === "light" ? <MoonIcon /> : <SunIcon />}
        </button>
        <button
          type="button"
          onClick={onOpenSettings}
          aria-label="Open settings"
          title="Settings (API keys, providers, defaults)"
          className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-vc-border text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
        >
          <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
          </svg>
        </button>
        <button
          type="button"
          onClick={onNewJob}
          className="rounded-md bg-vc-accent px-4 py-2 text-sm font-semibold text-vc-accentFg shadow-vc-flat transition-colors hover:bg-vc-accentHover active:scale-[0.98]"
        >
          New job
        </button>
      </div>
    </header>
  );
}

function SunIcon() {
  return (
    <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20.4 14.5A8.5 8.5 0 0 1 9.5 3.6 7 7 0 1 0 20.4 14.5Z" />
    </svg>
  );
}

function Metric({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <div className="rounded-md border border-vc-border bg-vc-soft px-3 py-1.5">
      <p className="font-mono text-[0.6rem] uppercase text-vc-faint">{label}</p>
      <p className={`mt-0.5 font-mono text-sm ${tone}`}>{value}</p>
    </div>
  );
}
