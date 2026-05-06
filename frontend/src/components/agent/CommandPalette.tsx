import { useEffect, useMemo, useRef, useState } from "react";

import {
  filterSlashCommands,
  parseSlashCommand,
  SLASH_COMMANDS,
  type SlashCommand,
} from "./slashCommands";

interface Props {
  open: boolean;
  onClose: () => void;
  onPick: (command: SlashCommand, args?: string) => void;
  commands?: SlashCommand[];
}

/**
 * Modal command palette: list of slash commands with keyboard arrow nav.
 * Triggered by the "/" hint button or by typing "/" at start of an empty composer.
 */
export function CommandPalette({ open, onClose, onPick, commands = SLASH_COMMANDS }: Props) {
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const filtered = useMemo(() => {
    return filterSlashCommands(query, commands);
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
        const directMatch = parseSlashCommand(query, commands);
        const picked = directMatch ?? (filtered[activeIdx] ? { command: filtered[activeIdx], args: "" } : null);
        if (picked) { onPick(picked.command, picked.args); onClose(); }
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
