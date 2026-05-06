import { useMemo, useState } from "react";

import { useAgent } from "../../hooks/useAgent";
import { CommandPalette, type SlashCommand } from "./CommandPalette";
import { Composer } from "./Composer";
import { MessageStream } from "./MessageStream";
import { SuggestionChips, type Suggestion } from "./SuggestionChips";

interface Props {
  /** Optional job context — agent can call get_job/get_clip with this binding. */
  jobId?: string | null;
  /** LLM provider override (e.g. "claude_oauth", "openai"). None = backend default. */
  provider?: string;
  /** Model id override. None = provider default. */
  model?: string;
}

/**
 * Agent panel — peer of Inspector in the 4-pane IDE layout.
 *
 * The PaneHeader chyron in App.tsx provides the "Agent" label + close
 * button + context chip. This component renders only the body:
 *   [ message stream (flex-1, scrollable) | suggestion chips | composer ]
 */
export function AgentPanel({ jobId, provider, model }: Props) {
  const { session, messages, isStreaming, error, send } = useAgent({ jobId, provider, model });
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [draft, setDraft] = useState<string | undefined>(undefined);

  const suggestions: Suggestion[] = useMemo(() => {
    if (jobId) {
      return [
        { label: "/explain low score", prompt: "Why did the lowest-scoring clip score that way?" },
        { label: "/extend +3s", prompt: "Extend the selected clip by 3 seconds and re-render it." },
        { label: "/hashtags",  prompt: "Suggest 8 viral hashtags for the highest-scoring clip." },
        { label: "/title",     prompt: "Suggest 3 alternative titles for the highest-scoring clip." },
      ];
    }
    return [
      { label: "/list jobs", prompt: "Show me my 5 most recent jobs with their statuses." },
      { label: "/help",      prompt: "What can you do? List your tools concisely." },
    ];
  }, [jobId]);

  function handleChip(prompt: string) {
    send(prompt);
  }

  function handleCommand(cmd: SlashCommand) {
    setDraft(cmd.prompt);
  }

  return (
    <div
      className="relative flex h-full min-h-0 flex-col overflow-hidden bg-vc-raised"
      aria-label="Agent assistant"
    >
      {/* 4px accent rail on the left — only --accent bleed in this panel */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-0 top-0 z-0 h-full w-[3px] bg-vc-accent/[0.08]"
      />

      <div className="relative z-10 flex h-full min-h-0 flex-col">
        <MessageStream messages={messages} isStreaming={isStreaming} />

        {error && (
          <div className="mx-4 mb-2 rounded-lg border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-xs text-vc-error">
            {error}
          </div>
        )}

        <SuggestionChips
          suggestions={suggestions}
          onPick={handleChip}
          disabled={isStreaming}
        />

        <Composer
          onSubmit={send}
          disabled={isStreaming || !session}
          draft={draft}
          onDraftConsumed={() => setDraft(undefined)}
          onSlashOpen={() => setPaletteOpen(true)}
        />
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onPick={handleCommand}
      />
    </div>
  );
}
