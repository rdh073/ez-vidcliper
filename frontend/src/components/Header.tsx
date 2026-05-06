interface HeaderProps {
  onNewJob: () => void;
}

export function Header({ onNewJob }: HeaderProps) {
  return (
    <header className="flex shrink-0 items-center justify-between border-b border-vc-divider bg-vc-paneHeader px-5 py-3">
      <div className="min-w-0">
        <h1 className="font-display text-lg font-semibold leading-tight text-vc-text">
          VidCliper Workbench
        </h1>
        <p className="mt-0.5 text-xs text-vc-muted">
          Pipeline, review, brand controls, and agent operations in one workspace.
        </p>
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onNewJob}
          className="rounded-md bg-vc-accent px-4 py-2 text-sm font-semibold text-[#06201d] shadow-vc-flat transition hover:bg-vc-accent/90 hover:shadow-vc active:translate-y-px"
        >
          New job
        </button>
      </div>
    </header>
  );
}
