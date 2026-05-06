import type { AgentSession } from "./types";

interface Props {
  session: AgentSession | null;
  onNewSession: () => void;
  onClose: () => void;
}

export function AgentHeader({ session, onNewSession, onClose }: Props) {
  const tokensTotal = session ? session.tokensIn + session.tokensOut : 0;
  const cost = session ? session.costUsd : 0;

  return (
    <header className="flex items-center justify-between border-b border-vc-border bg-vc-raised px-4 py-3">
      <div className="flex min-w-0 items-center gap-2">
        <span
          className="h-2 w-2 shrink-0 rounded-full bg-vc-success"
          aria-hidden="true"
        />
        <button
          type="button"
          className="truncate font-display text-sm font-semibold text-vc-text hover:text-vc-accent"
          title="Switch model (coming soon)"
        >
          {session?.model ?? "No session"}
        </button>
        {session && (
          <span className="ml-1 shrink-0 font-mono text-[0.62rem] uppercase text-vc-faint">
            {tokensTotal >= 1000 ? `${(tokensTotal / 1000).toFixed(1)}k` : tokensTotal} tk
            {", "}
            ${cost.toFixed(4)}
          </span>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-1.5">
        <button
          type="button"
          onClick={onNewSession}
          title="New chat"
          className="rounded-lg border border-vc-border px-2 py-1 text-xs text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
        >
          New chat
        </button>
        <button
          type="button"
          onClick={onClose}
          title="Close agent panel"
          aria-label="Close agent panel"
          className="rounded-lg px-2 py-1 text-xs text-vc-faint transition hover:text-vc-text"
        >
          Close
        </button>
      </div>
    </header>
  );
}
