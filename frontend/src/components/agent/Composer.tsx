import { useEffect, useRef, useState } from "react";

interface Props {
  onSubmit: (text: string) => void;
  disabled?: boolean;
  onSlashOpen?: () => void;
}

/**
 * Chat composer.
 *
 * Behaviour rules from design system:
 * - Focus ring uses the saturated action color in the panel.
 * - Submit on Enter; Shift+Enter inserts a newline.
 * - "/" at start of an empty composer opens the command palette.
 * - data-agent-composer="true" so global Cmd/Ctrl+K still closes the panel from inside.
 */
export function Composer({ onSubmit, disabled, onSlashOpen }: Props) {
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const wasDisabledRef = useRef(Boolean(disabled));
  const [text, setText] = useState("");

  // Auto-grow between MIN_PX and MAX_PX. Past that the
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
        name="agentPrompt"
        placeholder="Describe the clip you want, paste a URL, or ask the agent anything. Type / for commands."
        disabled={disabled}
        data-agent-composer="true"
        className="block w-full resize-none rounded-md border border-vc-border bg-vc-bg/55 px-3 py-2 text-sm leading-relaxed text-vc-text outline-none transition-colors placeholder:text-vc-faint focus:border-vc-accent focus:[box-shadow:0_0_0_2px_rgb(91_126_248_/_0.25)]"
        style={{ minHeight: `${MIN_PX}px`, maxHeight: `${MAX_PX}px` }}
      />
      <div className="mt-2 flex items-center justify-between">
        <div className="flex gap-1.5 text-vc-faint">
          <button
            type="button"
            title="Slash commands"
            onClick={onSlashOpen}
            className="rounded-md border border-vc-border bg-vc-bg/45 px-2 py-1 font-mono text-xs hover:text-vc-text"
          >
            /
          </button>
          <span className="font-mono text-[0.6rem] text-vc-faint/60">
            Enter sends, Shift+Enter newline
          </span>
        </div>
        <button
          type="submit"
          disabled={!text.trim() || disabled}
          className="rounded-md bg-vc-accent px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-vc-accentHover disabled:cursor-not-allowed disabled:opacity-40"
        >
          Send
        </button>
      </div>
    </form>
  );
}
