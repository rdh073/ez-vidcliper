interface HeaderProps {
  onNewJob: () => void;
  onToggleAgent?: () => void;
  agentOpen?: boolean;
}

export function Header({ onNewJob, onToggleAgent, agentOpen }: HeaderProps) {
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
      <div className="flex items-center gap-2">
        {onToggleAgent && (
          <button
            type="button"
            onClick={onToggleAgent}
            title="Toggle agent panel (⌘K)"
            aria-pressed={agentOpen ?? false}
            className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs font-medium transition ${
              agentOpen
                ? "border-vc-accent/50 bg-vc-accent/10 text-vc-accent"
                : "border-vc-border bg-vc-soft text-vc-muted hover:border-vc-borderStrong hover:text-vc-text"
            }`}
          >
            <span className="font-mono text-[0.6rem] uppercase tracking-[0.16em]">⌘K</span>
            <span>Agent</span>
          </button>
        )}
        <button
          type="button"
          onClick={onNewJob}
          className="rounded-xl bg-vc-accent px-4 py-2 text-sm font-semibold text-white shadow-vc transition hover:opacity-90 active:translate-y-px"
        >
          + New job
        </button>
      </div>
    </header>
  );
}
