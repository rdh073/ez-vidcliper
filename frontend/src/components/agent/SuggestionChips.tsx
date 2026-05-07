interface Suggestion {
  label: string;          // visible text (e.g. "/extend +3s")
  prompt: string;         // what gets sent (e.g. "Extend this clip by 3 seconds")
  allowTools?: boolean;   // dashboard actions opt in; plain help/chat leaves tools off
}

interface Props {
  suggestions: Suggestion[];
  onPick: (suggestion: Suggestion) => void;
  disabled?: boolean;
}

/**
 * Horizontal-scroll chip row above the composer. Job-scoped suggestions only:
 * never generic "How can I help?" copy (per anti-pattern #6).
 */
export function SuggestionChips({ suggestions, onPick, disabled }: Props) {
  if (suggestions.length === 0) return null;
  return (
    <div className="shrink-0 border-t border-vc-divider bg-vc-bg px-3 py-2.5">
      <div className="mx-auto flex w-full max-w-[760px] gap-2 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {suggestions.map((s, i) => (
          <button
            key={i}
            type="button"
            disabled={disabled}
            onClick={() => onPick(s)}
            className="inline-flex h-8 shrink-0 items-center rounded-sm border border-vc-border bg-vc-panel px-3 font-mono text-[0.72rem] text-vc-muted transition hover:border-vc-accent/50 hover:bg-vc-accentSoft hover:text-vc-accent disabled:cursor-not-allowed disabled:opacity-40"
          >
            {s.label}
          </button>
        ))}
      </div>
    </div>
  );
}

export type { Suggestion };
