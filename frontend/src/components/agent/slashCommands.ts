export interface SlashCommand {
  command: string;
  description: string;
  prompt: string;
  allowTools?: boolean;
}

export interface SlashCommandMatch {
  command: SlashCommand;
  args: string;
}

export const SLASH_COMMANDS: SlashCommand[] = [
  { command: "/create-clip", description: "Create a VidCliper job from a video URL", prompt: "Use create_job to create a VidCliper clipping job. Ask me for the source URL if I did not include one.", allowTools: true },
  { command: "/ytvid_ingest_video", description: "Ingest a YouTube video in YTVid.Chat", prompt: "Use ytvid_ingest_video to ingest a YouTube video for summary or video Q&A. Ask me for the YouTube URL if I did not include one.", allowTools: true },
  { command: "/beatmap", description: "Review hook, proof, steps, and CTA structure", prompt: "Review the active job against a Hook -> Proof -> Steps -> CTA beat map. Point out weak sections and suggest edits.", allowTools: true },
  { command: "/broll", description: "Suggest transcript-aware B-roll moments", prompt: "Find transcript-aware B-roll opportunities for the active clips and explain what visuals would fit each moment.", allowTools: true },
  { command: "/captions", description: "Audit caption timing and emphasis", prompt: "Audit caption timing, highlighted words, and readability for the selected or highest-scoring clip.", allowTools: true },
  { command: "/extend", description: "Extend the selected clip's end time", prompt: "Extend the selected clip by 3 seconds.", allowTools: true },
  { command: "/shorten", description: "Shorten the selected clip", prompt: "Shorten the selected clip by 3 seconds.", allowTools: true },
  { command: "/rerender", description: "Re-render the selected clip", prompt: "Re-render the selected clip with the same settings.", allowTools: true },
  { command: "/explain", description: "Explain why a clip scored low", prompt: "Why did the lowest-scoring clip score that way?", allowTools: true },
  { command: "/hashtags", description: "Generate hashtags for a clip", prompt: "Suggest 8 viral hashtags for the highest-scoring clip.", allowTools: true },
  { command: "/title", description: "Suggest a new title", prompt: "Suggest 3 alternative titles for the highest-scoring clip.", allowTools: true },
];

export function parseSlashCommand(
  input: string,
  commands: SlashCommand[] = SLASH_COMMANDS,
): SlashCommandMatch | null {
  const trimmed = input.trim();
  if (!trimmed) return null;

  const match = /^\/?([^\s]+)(?:\s+([\s\S]*))?$/.exec(trimmed);
  if (!match) return null;

  const token = normalizeCommandToken(match[1]);
  const command = commands.find((candidate) => normalizeCommandToken(candidate.command) === token);
  if (!command) return null;

  return { command, args: (match[2] ?? "").trim() };
}

export function filterSlashCommands(
  input: string,
  commands: SlashCommand[] = SLASH_COMMANDS,
): SlashCommand[] {
  const query = input.trim().toLowerCase();
  if (!query) return commands;

  const directMatch = parseSlashCommand(input, commands);
  if (directMatch) return [directMatch.command];

  const commandToken = query.split(/\s+/, 1)[0];
  return commands.filter((command) => (
    command.command.toLowerCase().includes(commandToken)
    || command.description.toLowerCase().includes(query)
  ));
}

function normalizeCommandToken(token: string): string {
  return token.replace(/^\/+/, "").toLowerCase();
}
