import { useMemo, useState } from "react";

import { useAgent } from "../../hooks/useAgent";
import type { BuiltinToolName } from "../../lib/agent-api";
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
}

/**
 * Agent panel: peer of Inspector in the 4-pane IDE layout.
 *
 * The PaneHeader chyron in App.tsx provides the "Agent" label + close
 * button + context chip. This component renders only the body:
 *   [ message stream (flex-1, scrollable) | suggestion chips | composer ]
 */
export function AgentPanel({ jobId, provider, model, builtinTools }: Props) {
  const { session, messages, isStreaming, error, send } = useAgent({
    jobId, provider, model, builtinTools,
  });
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [pendingCreateClip, setPendingCreateClip] = useState(false);
  const [pendingYtvidIngest, setPendingYtvidIngest] = useState(false);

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

  function handleChip(suggestion: Suggestion) {
    if (suggestion.label === "/create-clip") {
      setPendingCreateClip(true);
    }
    if (suggestion.label === "/ytvid_ingest_video") {
      setPendingYtvidIngest(true);
    }
    send(suggestion.prompt, { allowTools: suggestion.allowTools });
  }

  function handleCommand(cmd: SlashCommand, args = "") {
    setPendingCreateClip(cmd.command === "/create-clip" && !args.trim());
    setPendingYtvidIngest(cmd.command === "/ytvid_ingest_video" && !args.trim());
    send(commandPrompt(cmd, args), { allowTools: cmd.allowTools ?? true });
  }

  function handleSubmit(text: string) {
    const typedCommand = parseSlashCommand(text);
    if (typedCommand) {
      const { command, args } = typedCommand;
      setPendingCreateClip(command.command === "/create-clip" && !args.trim());
      setPendingYtvidIngest(command.command === "/ytvid_ingest_video" && !args.trim());
      send(commandPrompt(command, args), { allowTools: command.allowTools ?? true });
      return;
    }

    if (pendingCreateClip) {
      setPendingCreateClip(false);
      send(createClipPrompt(text), { allowTools: true });
      return;
    }

    if (pendingYtvidIngest) {
      const url = extractYoutubeUrl(text);
      setPendingYtvidIngest(false);
      send(ytvidIngestPrompt(url ?? text), { allowTools: true });
      return;
    }

    send(text);
  }

  return (
    <div
      className="relative flex h-full min-h-0 flex-col overflow-hidden bg-vc-raised"
      aria-label="Agent assistant"
    >
      {/* 4px accent rail on the left. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-0 top-0 z-0 h-full w-[3px] bg-vc-accent/[0.08]"
      />

      <div className="relative z-10 flex h-full min-h-0 flex-col">
        <div className="border-b border-vc-divider bg-vc-soft/55 px-4 py-2">
          <div className="flex flex-wrap items-center gap-2 font-mono text-[0.62rem] uppercase text-vc-faint">
            <span className="rounded-full border border-vc-border bg-vc-bg/60 px-2 py-0.5">
              {session?.model ?? "session pending"}
            </span>
            <span className="rounded-full border border-vc-border bg-vc-bg/60 px-2 py-0.5">
              {jobId ? `job ${jobId.slice(0, 8)}` : "global"}
            </span>
            <span className="rounded-full border border-vc-border bg-vc-bg/60 px-2 py-0.5">
              tools visible in timeline
            </span>
          </div>
          <div className="mt-2 grid grid-cols-4 overflow-hidden rounded-md border border-vc-border bg-vc-bg/50 text-center font-mono text-[0.58rem] uppercase">
            <span className="border-r border-vc-divider px-2 py-1 text-vc-accent">Brief</span>
            <span className="border-r border-vc-divider px-2 py-1 text-vc-progress">Plan</span>
            <span className="border-r border-vc-divider px-2 py-1 text-vc-score">Edit</span>
            <span className="px-2 py-1 text-vc-success">Review</span>
          </div>
        </div>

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
          onSubmit={handleSubmit}
          disabled={isStreaming || !session}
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

function extractYoutubeUrl(text: string): string | null {
  const match = /(https?:\/\/(?:www\.)?(?:youtube\.com|youtu\.be)\/\S+)/i.exec(text);
  return match?.[1] ?? null;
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
