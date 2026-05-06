import { useEffect, useRef, useState } from "react";

interface Props {
  onSubmit: (text: string) => void;
  disabled?: boolean;
  /** When set, the composer pre-fills with this and focuses (used by chips). */
  draft?: string;
  onDraftConsumed?: () => void;
  onSlashOpen?: () => void;
}

/**
 * Chat composer.
 *
 * Behaviour rules from design system:
 * - Cyan focus ring (--accent-cyan) is the ONLY saturated color in the panel.
 * - Submit on Enter; Shift+Enter inserts a newline.
 * - "/" at start of an empty composer opens the command palette.
 * - data-agent-composer="true" so global ⌘K still closes the panel from inside.
 */
export function Composer({ onSubmit, disabled, draft, onDraftConsumed, onSlashOpen }: Props) {
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const [text, setText] = useState("");

  useEffect(() => {
    if (draft && ref.current) {
      setText(draft);
      ref.current.focus();
      onDraftConsumed?.();
    }
  }, [draft, onDraftConsumed]);

  // Auto-grow between MIN_PX (≈3 rows) and MAX_PX (≈10 rows). Past that the
  // textarea scrolls internally instead of pushing the message stream.
  const MIN_PX = 72;
  const MAX_PX = 280;

  function autoSize() {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.max(MIN_PX, Math.min(el.scrollHeight, MAX_PX))}px`;
  }

  useEffect(() => {
    autoSize();
  }, []);

  function handleKey(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
      return;
    }
    if (e.key === "/" && text.length === 0) {
      e.preventDefault();
      onSlashOpen?.();
      return;
    }
  }

  function submit() {
    const v = text.trim();
    if (!v || disabled) return;
    onSubmit(v);
    setText("");
    if (ref.current) ref.current.style.height = `${MIN_PX}px`;
  }

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); submit(); }}
      className="border-t border-vc-border bg-vc-soft p-3"
    >
      <textarea
        ref={ref}
        rows={3}
        value={text}
        onChange={(e) => { setText(e.target.value); autoSize(); }}
        onKeyDown={handleKey}
        placeholder="Describe the clip you want, paste a URL, or ask the agent anything. Type / for commands."
        disabled={disabled}
        data-agent-composer="true"
        className="block w-full resize-none rounded-md border border-vc-border bg-vc-bg/40 px-3 py-2 text-sm leading-relaxed text-vc-text outline-none transition placeholder:text-vc-faint focus:border-vc-accent focus:[box-shadow:0_0_0_2px_rgb(99_102_241_/_0.25)]"
        style={{ minHeight: `${MIN_PX}px`, maxHeight: `${MAX_PX}px` }}
      />
      <div className="mt-2 flex items-center justify-between">
        <div className="flex gap-1.5 text-vc-faint">
          <button
            type="button"
            title="Slash commands"
            onClick={onSlashOpen}
            className="rounded-md px-1.5 py-1 font-mono text-xs hover:text-vc-text"
          >
            /
          </button>
          <span className="font-mono text-[0.6rem] text-vc-faint/60">
            ↵ send · ⇧↵ newline
          </span>
        </div>
        <button
          type="submit"
          disabled={!text.trim() || disabled}
          className="rounded-lg bg-vc-accent px-3 py-1.5 text-xs font-semibold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Send ⏎
        </button>
      </div>
    </form>
  );
}
