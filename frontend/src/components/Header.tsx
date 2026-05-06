interface HeaderProps {
  onNewJob: () => void;
}

export function Header({ onNewJob }: HeaderProps) {
  return (
    <header className="flex items-center justify-between border-b border-vc-border px-6 py-4">
      <div>
        <p className="font-mono text-[0.65rem] uppercase tracking-[0.22em] text-vc-score">
          VidCliper AI
        </p>
        <h1 className="font-display text-xl font-bold leading-tight">
          Auto-clip workstation
        </h1>
      </div>
      <button
        type="button"
        onClick={onNewJob}
        className="rounded-xl bg-vc-accent px-4 py-2 text-sm font-semibold text-white shadow-vc transition hover:opacity-90 active:translate-y-px"
      >
        + New job
      </button>
    </header>
  );
}
