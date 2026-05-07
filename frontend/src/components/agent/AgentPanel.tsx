import { useMemo, useState } from "react";

import { useAgent } from "../../hooks/useAgent";
import type { BuiltinToolName } from "../../lib/agent-api";
import { useAgentStore } from "../../store/useAgentStore";
import { AgentProviderSwitch } from "./AgentProviderSwitch";
import { CommandPalette } from "./CommandPalette";
import { Composer } from "./Composer";
import { MessageStream } from "./MessageStream";
import { SuggestionChips, type Suggestion } from "./SuggestionChips";
import { parseSlashCommand, type SlashCommand } from "./slashCommands";

interface Props {
  /** Optional job context: agent can call get_job/get_clip with this binding. */
  jobId?: string | null;
  /** LLM provider override (e.g. "claude_oauth", "openai"). None = backend default. */
  provider?: string;
  /** Model id override. None = provider default. */
  model?: string;
  /** Provider-side built-in tools to enable on this session. */
  builtinTools?: BuiltinToolName[];
  /** Whether the pane is currently filling the viewport. */
  fullscreen?: boolean;
  /** Toggle the pane between docked and fullscreen layouts. */
  onToggleFullscreen?: () => void;
}

/**
 * Agent panel: peer of Inspector in the 4-pane IDE layout.
 *
 * The PaneHeader chyron in App.tsx provides the "Agent" label + close
 * button + context chip. This component renders only the body:
 *   [ message stream (flex-1, scrollable) | suggestion chips | composer ]
 */
export function AgentPanel({
  jobId,
  provider,
  model,
  builtinTools,
  fullscreen = false,
  onToggleFullscreen,
}: Props) {
  const { session, messages, isStreaming, error, send, newSession } = useAgent({
    jobId, provider, model, builtinTools,
  });
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [pendingCreateClip, setPendingCreateClip] = useState(false);
  const [pendingYtvidIngest, setPendingYtvidIngest] = useState(false);

  // Provider/model/builtin-tools switcher reads + writes the store directly.
  // Living inside the panel (not just in the docked PaneHeader chyron) means
  // compact viewports can also reach these controls.
  const switchProvider = useAgentStore((s) => s.provider);
  const switchModel = useAgentStore((s) => s.model);
  const switchBuiltinTools = useAgentStore((s) => s.builtinTools);
  const setConfig = useAgentStore((s) => s.setConfig);
  const setSelectionTouched = useAgentStore((s) => s.setSelectionTouched);

  function handleNewChat() {
    setPendingCreateClip(false);
    setPendingYtvidIngest(false);
    void newSession().catch(() => undefined);
  }

  const suggestions: Suggestion[] = useMemo(() => {
    if (jobId) {
      return [
        { label: "/beat map", prompt: "Review this job against a Hook -> Proof -> Steps -> CTA beat map and suggest fixes.", allowTools: true },
        { label: "/b-roll pass", prompt: "Find transcript-aware B-roll opportunities for the active clips.", allowTools: true },
        { label: "/explain low score", prompt: "Why did the lowest-scoring clip score that way?", allowTools: true },
        { label: "/extend +3s", prompt: "Extend the selected clip by 3 seconds and re-render it.", allowTools: true },
        { label: "/captions",  prompt: "Audit captions and highlighted words for the selected or highest-scoring clip.", allowTools: true },
      ];
    }
    return [
      { label: "/create-clip", prompt: "Use create_job to create a VidCliper clipping job. Ask me for the source URL if I did not include one.", allowTools: true },
      { label: "/ytvid_ingest_video", prompt: "Use ytvid_ingest_video to ingest a YouTube video for summary or video Q&A. Ask me for the YouTube URL if I did not include one.", allowTools: true },
      { label: "/list jobs", prompt: "Show me my 5 most recent jobs with their statuses.", allowTools: true },
      { label: "/help",      prompt: "What can you do?" },
    ];
  }, [jobId]);

  const agentState = isStreaming ? "running" : session ? "ready" : "connecting";

  function handleChip(suggestion: Suggestion) {
    if (suggestion.label === "/create-clip") {
      setPendingCreateClip(true);
    }
    if (suggestion.label === "/ytvid_ingest_video") {
      setPendingYtvidIngest(true);
    }
    send(suggestion.prompt, {
      allowTools: suggestion.allowTools,
      displayText: suggestion.label,
    });
  }

  function handleCommand(cmd: SlashCommand, args = "") {
    setPendingCreateClip(cmd.command === "/create-clip" && !args.trim());
    setPendingYtvidIngest(cmd.command === "/ytvid_ingest_video" && !args.trim());
    send(commandPrompt(cmd, args), {
      allowTools: cmd.allowTools ?? true,
      displayText: commandDisplayText(cmd, args),
    });
  }

  function handleSubmit(text: string) {
    const typedCommand = parseSlashCommand(text);
    if (typedCommand) {
      const { command, args } = typedCommand;
      setPendingCreateClip(command.command === "/create-clip" && !args.trim());
      setPendingYtvidIngest(command.command === "/ytvid_ingest_video" && !args.trim());
      send(commandPrompt(command, args), {
        allowTools: command.allowTools ?? true,
        displayText: text.trim(),
      });
      return;
    }

    if (pendingCreateClip) {
      setPendingCreateClip(false);
      send(createClipPrompt(text), { allowTools: true, displayText: text });
      return;
    }

    if (pendingYtvidIngest) {
      setPendingYtvidIngest(false);
      send(ytvidIngestPrompt(text), { allowTools: true, displayText: text });
      return;
    }

    send(text);
  }

  // SuggestionChips render only on empty state. Once the first turn lands
  // they become permanent visual debt.
  const showSuggestions = messages.length === 0;

  return (
    <div
      className="relative flex h-full min-h-0 flex-col overflow-hidden bg-vc-bg"
      aria-label="Agent assistant"
    >
      <div className="shrink-0 border-b border-vc-divider bg-vc-panel/95 px-3 py-2 shadow-vc-flat">
        <div className="mx-auto flex w-full max-w-[760px] items-center gap-2">
          <AgentProviderSwitch
            provider={switchProvider}
            model={switchModel}
            builtinTools={switchBuiltinTools}
            onChange={(p, m, b) => {
              setSelectionTouched(true);
              setConfig({ provider: p, model: m, builtinTools: b });
            }}
          />
          <span
            role="status"
            className={`inline-flex h-7 shrink-0 items-center gap-1.5 rounded-sm border px-2 font-mono text-[10.5px] uppercase tracking-[0.08em] ${
              isStreaming
                ? "border-vc-progress/45 bg-vc-progress/10 text-vc-progress"
                : session
                  ? "border-vc-success/35 bg-vc-success/10 text-vc-success"
                  : "border-vc-border bg-vc-soft text-vc-muted"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 rounded-full ${
                isStreaming
                  ? "bg-vc-progress motion-safe:animate-pulse"
                  : session
                    ? "bg-vc-success"
                    : "bg-vc-muted"
              }`}
            />
            {agentState}
          </span>
          <div className="min-w-0 flex-1" />
          {onToggleFullscreen && (
            <button
              type="button"
              onClick={onToggleFullscreen}
              aria-label={fullscreen ? "Exit fullscreen agent" : "Fullscreen agent"}
              aria-pressed={fullscreen}
              title={fullscreen ? "Exit fullscreen agent" : "Fullscreen agent"}
              className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-sm border border-vc-border bg-vc-soft text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
            >
              {fullscreen ? <DockIcon /> : <FullscreenIcon />}
            </button>
          )}
          {messages.length > 0 && (
            <button
              type="button"
              onClick={handleNewChat}
              disabled={isStreaming}
              aria-label="Start a new chat"
              title="Start a new chat (clears the current conversation)"
              className="inline-flex h-7 shrink-0 items-center gap-1 rounded-sm border border-vc-border bg-vc-soft px-2 font-mono text-[10.5px] uppercase tracking-[0.08em] text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text disabled:cursor-not-allowed disabled:opacity-40"
            >
              <span aria-hidden="true">+</span>
              <span>new</span>
            </button>
          )}
        </div>
      </div>

      <MessageStream messages={messages} isStreaming={isStreaming} />

      {error && (
        <div
          role="alert"
          className="mx-4 mb-2 shrink-0 rounded-md border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-[13px] text-vc-error"
        >
          {error}
        </div>
      )}

      {showSuggestions && (
        <SuggestionChips
          suggestions={suggestions}
          onPick={handleChip}
          disabled={isStreaming}
        />
      )}

      <Composer
        onSubmit={handleSubmit}
        disabled={isStreaming || !session}
        onSlashOpen={() => setPaletteOpen(true)}
      />

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onPick={handleCommand}
      />
    </div>
  );
}

function FullscreenIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="h-3.5 w-3.5"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M4 9V4h5" />
      <path d="M20 9V4h-5" />
      <path d="M4 15v5h5" />
      <path d="M20 15v5h-5" />
    </svg>
  );
}

function DockIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="h-3.5 w-3.5"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M9 4v5H4" />
      <path d="M15 4v5h5" />
      <path d="M9 20v-5H4" />
      <path d="M15 20v-5h5" />
    </svg>
  );
}

function commandPrompt(command: SlashCommand, args: string): string {
  if (command.command === "/create-clip") {
    return createClipPrompt(args);
  }

  if (command.command === "/ytvid_ingest_video") {
    return ytvidIngestPrompt(args);
  }

  const value = args.trim();
  if (!value) return command.prompt;
  return `${command.prompt}\n\nAdditional input:\n${value}`;
}

function commandDisplayText(command: SlashCommand, args: string): string {
  const value = args.trim();
  return value ? `${command.command} ${value}` : command.command;
}

function createClipPrompt(input: string): string {
  const value = input.trim();
  if (!value) {
    return "Use create_job to create a VidCliper clipping job. Ask me for the source URL if I did not include one.";
  }
  return (
    "Use create_job to create a VidCliper clipping job from this source URL. "
    + "If this is not a usable video URL or source, ask me for the source instead of calling a tool.\n\n"
    + value
  );
}

function ytvidIngestPrompt(input: string): string {
  const value = input.trim();
  if (!value) {
    return "Use ytvid_ingest_video to ingest a YouTube video for summary or video Q&A. Ask me for the YouTube URL if I did not include one.";
  }
  return (
    "Use ytvid_ingest_video to ingest this YouTube video for summary or video Q&A. "
    + "If this is not a valid YouTube URL, ask me for the URL instead of calling a tool.\n\n"
    + value
  );
}
