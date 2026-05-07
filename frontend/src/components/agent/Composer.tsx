import { useEffect, useRef, useState } from "react";

interface Props {
  onSubmit: (text: string) => void;
  disabled?: boolean;
  onSlashOpen?: () => void;
}

/**
 * Chat composer — Quiet Rail style.
 *
 * One bordered container holds both the textarea and an inline action
 * row separated by a thin divider. The action row carries: slash-palette
 * button, kbd hint, and the accent-fill Send. The whole container shows
 * its focus state (border-vc-accent) when the textarea has focus, so
 * the entire composer reads as a single affordance.
 *
 * Behaviour:
 * - Submit on Enter; Shift+Enter inserts a newline.
 * - "/" at start of an empty composer opens the command palette.
 * - Auto-grows between MIN_PX and MAX_PX; scrolls internally past that.
 * - data-agent-composer="true" so global Cmd/Ctrl+K still closes the
 *   panel from inside the textarea.
 */
export function Composer({ onSubmit, disabled, onSlashOpen }: Props) {
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const wasDisabledRef = useRef(Boolean(disabled));
  const [text, setText] = useState("");

  const MIN_PX = 64;
  const MAX_PX = 240;

  function autoSize() {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.max(MIN_PX, Math.min(el.scrollHeight, MAX_PX))}px`;
  }

  useEffect(() => {
    autoSize();
  }, []);

  useEffect(() => {
    const wasDisabled = wasDisabledRef.current;
    const isDisabled = Boolean(disabled);
    wasDisabledRef.current = isDisabled;
    if (!wasDisabled || isDisabled) return;

    const frame = window.requestAnimationFrame(() => {
      ref.current?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [disabled]);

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

  const canSend = text.trim().length > 0 && !disabled;

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); submit(); }}
      // Gradient join replaces a hard top border so the composer reads as
      // an extension of the stream rather than a separate panel.
      className="bg-linear-to-b from-vc-raised/0 to-vc-bg px-3 pb-3 pt-2"
    >
      <div className="rounded-md border border-vc-border bg-vc-sunken transition-colors focus-within:border-vc-accent">
        <textarea
          ref={ref}
          rows={3}
          value={text}
          onChange={(e) => { setText(e.target.value); autoSize(); }}
          onKeyDown={handleKey}
          name="agentPrompt"
          placeholder="Describe a clip, paste a URL, or type / for commands."
          disabled={disabled}
          aria-label="Message agent"
          data-agent-composer="true"
          className="block w-full resize-none bg-transparent px-3 py-2 text-[14px] leading-[1.55] text-vc-text placeholder:text-vc-muted focus:outline-hidden disabled:cursor-not-allowed disabled:opacity-60"
          style={{ minHeight: `${MIN_PX}px`, maxHeight: `${MAX_PX}px` }}
        />

        <div className="flex items-center gap-2 border-t border-vc-divider/60 px-2 py-1.5">
          <button
            type="button"
            title="Slash commands"
            aria-label="Open slash commands"
            onClick={onSlashOpen}
            disabled={disabled}
            className="inline-flex h-8 w-8 items-center justify-center rounded-sm border border-vc-border font-mono text-[12px] text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text disabled:cursor-not-allowed disabled:opacity-50"
          >
            /
          </button>
          <span className="hidden font-mono text-[11px] text-vc-muted sm:inline">
            Enter sends · Shift+Enter newline
          </span>
          <button
            type="submit"
            disabled={!canSend}
            className="ml-auto inline-flex h-8 items-center gap-1 rounded-md bg-vc-accent px-3 text-[12px] font-semibold text-vc-accentFg transition hover:bg-vc-accentHover disabled:cursor-not-allowed disabled:opacity-40"
          >
            Send
            <span aria-hidden="true">→</span>
          </button>
        </div>
      </div>
    </form>
  );
}
