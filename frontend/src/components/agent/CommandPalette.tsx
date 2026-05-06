import { useEffect, useMemo, useRef, useState } from "react";

export interface SlashCommand {
  command: string;       // "/extend"
  description: string;   // "Extend the selected clip's end time"
  prompt: string;        // sent to agent when picked
  allowTools?: boolean;  // command actions opt in to backend tools
}

const DEFAULT_COMMANDS: SlashCommand[] = [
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

interface Props {
  open: boolean;
  onClose: () => void;
  onPick: (command: SlashCommand) => void;
  commands?: SlashCommand[];
}

/**
 * Modal command palette: list of slash commands with keyboard arrow nav.
 * Triggered by the "/" hint button or by typing "/" at start of an empty composer.
 */
export function CommandPalette({ open, onClose, onPick, commands = DEFAULT_COMMANDS }: Props) {
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter(
      (c) => c.command.toLowerCase().includes(q) || c.description.toLowerCase().includes(q),
    );
  }, [commands, query]);

  useEffect(() => {
    if (activeIdx >= filtered.length) {
      setActiveIdx(Math.max(0, filtered.length - 1));
    }
  }, [activeIdx, filtered.length]);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActiveIdx(0);
    const frame = window.requestAnimationFrame(() => inputRef.current?.focus());
    return () => window.cancelAnimationFrame(frame);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") { e.preventDefault(); onClose(); return; }
      if (e.key === "ArrowDown") {
        e.preventDefault();
        if (filtered.length === 0) return;
        setActiveIdx((i) => (i + 1) % Math.max(1, filtered.length));
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        if (filtered.length === 0) return;
        setActiveIdx((i) => (i - 1 + filtered.length) % Math.max(1, filtered.length));
        return;
      }
      if (e.key === "Enter") {
        e.preventDefault();
        const cmd = filtered[activeIdx];
        if (cmd) { onPick(cmd); onClose(); }
        return;
      }
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, filtered, activeIdx, onClose, onPick]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-vc-bg/80 px-4 pt-[18vh]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
    >
      <div
        className="w-full max-w-lg overflow-hidden rounded-vc border border-vc-borderStrong bg-vc-raised shadow-vc"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="border-b border-vc-border px-3 py-2">
          <p className="mb-2 font-mono text-[0.62rem] uppercase text-vc-faint">Slash commands</p>
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => { setQuery(e.target.value); setActiveIdx(0); }}
            placeholder="Type a command..."
            className="block w-full bg-transparent font-mono text-sm text-vc-text outline-none placeholder:text-vc-faint"
          />
        </div>
        <ul className="max-h-72 overflow-auto py-1.5">
          {filtered.length === 0 && (
            <li className="px-3 py-3 text-sm text-vc-faint">No matching commands.</li>
          )}
          {filtered.map((c, i) => (
            <li key={c.command}>
              <button
                type="button"
                onMouseEnter={() => setActiveIdx(i)}
                onClick={() => { onPick(c); onClose(); }}
                className={`flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm transition-colors ${
                  i === activeIdx
                    ? "bg-vc-accent/10 text-vc-accent"
                    : "text-vc-text hover:bg-vc-soft"
                }`}
              >
                <span className="font-mono">{c.command}</span>
                <span className="truncate text-[0.72rem] text-vc-muted">{c.description}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
