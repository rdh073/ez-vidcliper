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

  function autoSize() {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }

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
    if (ref.current) ref.current.style.height = "auto";
  }

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); submit(); }}
      className="border-t border-vc-border bg-vc-soft p-3"
    >
      <textarea
        ref={ref}
        rows={1}
        value={text}
        onChange={(e) => { setText(e.target.value); autoSize(); }}
        onKeyDown={handleKey}
        placeholder="Ask anything, or type / for commands"
        disabled={disabled}
        data-agent-composer="true"
        className="block w-full resize-none bg-transparent text-sm text-vc-text outline-none placeholder:text-vc-faint focus:[box-shadow:inset_0_0_0_2px_var(--vc-accent-cyan,#22D3EE)33]"
        style={{
          // The cyan focus glow — this is the only saturated color in the panel.
          // We use a CSS variable fallback so the glow degrades gracefully.
          // 33 == 20% alpha hex suffix.
        }}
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
