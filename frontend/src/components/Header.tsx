interface HeaderProps {
  onNewJob: () => void;
}

export function Header({ onNewJob }: HeaderProps) {
  return (
    <header className="flex shrink-0 items-center justify-between border-b border-vc-border px-6 py-3">
      <div>
        <p className="font-mono text-[0.62rem] uppercase tracking-[0.22em] text-vc-score">
          VidCliper AI
        </p>
        <h1 className="font-display text-2xl italic leading-[1.05] tracking-tight">
          Auto-clip workstation
        </h1>
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onNewJob}
          className="rounded-md bg-vc-accent px-4 py-2 text-sm font-semibold text-white shadow-vc-flat transition hover:bg-vc-accent/90 hover:shadow-vc active:translate-y-px"
        >
          + New job
        </button>
      </div>
    </header>
  );
}
