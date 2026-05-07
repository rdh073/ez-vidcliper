import { useEffect, useRef, useState } from "react";

import { UserMessage } from "./UserMessage";
import { AssistantMessage } from "./AssistantMessage";
import type { Message } from "./types";

interface Props {
  messages: Message[];
  isStreaming: boolean;
}

/**
 * Scrollable message stream — Quiet Rail style.
 *
 * Stream container is wrapped in aria-live="polite" so screen readers
 * announce new tokens / tool calls without interrupting current speech.
 * Auto-scrolls to bottom by default; if the user scrolls up far enough
 * (>80px from bottom) we surface a "Scroll to latest" pill instead of
 * fighting their scroll position.
 */
export function MessageStream({ messages, isStreaming }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [stickToBottom, setStickToBottom] = useState(true);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !stickToBottom) return;
    el.scrollTop = el.scrollHeight;
  }, [messages, isStreaming, stickToBottom]);

  function handleScroll(e: React.UIEvent<HTMLDivElement>) {
    const t = e.currentTarget;
    const distanceFromBottom = t.scrollHeight - t.scrollTop - t.clientHeight;
    setStickToBottom(distanceFromBottom < 80);
  }

  function jumpToBottom() {
    const el = containerRef.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
    setStickToBottom(true);
  }

  if (messages.length === 0) {
    return <EmptyState />;
  }

  return (
    <div className="relative flex-1 overflow-hidden">
      <div
        ref={containerRef}
        onScroll={handleScroll}
        aria-live="polite"
        aria-relevant="additions text"
        className="h-full space-y-5 overflow-auto px-4 py-5"
      >
        {messages.map((m) =>
          m.role === "user"
            ? <UserMessage key={m.id} turn={m} />
            : <AssistantMessage key={m.id} turn={m} />
        )}
      </div>

      {!stickToBottom && (
        <button
          type="button"
          onClick={jumpToBottom}
          className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full border border-vc-border bg-vc-soft/95 px-3 py-1 text-[11px] font-medium text-vc-muted backdrop-blur-sm transition hover:border-vc-borderStrong hover:text-vc-text"
        >
          Scroll to latest
        </button>
      )}
    </div>
  );
}

/**
 * Empty state — content-led zero state.
 *
 * Replaces the prior dashed-border block. One sentence of guidance with
 * the slash hint inline; the parent (AgentPanel) renders SuggestionChips
 * directly above the composer when messages.length === 0, so the chips
 * + this caption together form the full zero state without any boxed
 * container.
 */
function EmptyState() {
  return (
    <div className="flex flex-1 flex-col justify-end px-4 pb-3 pt-5">
      <div className="relative pl-5">
        <span aria-hidden="true" className="absolute left-0 top-1 bottom-2 w-px bg-vc-gutterRule" />
        <p className="mb-1 flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.04em] text-vc-accent">
          <span aria-hidden="true">◆</span>
          <span>assistant</span>
        </p>
        <p className="text-[14px] leading-[1.65] text-vc-body">
          Ask me to read your jobs, explain a low score, or rerender a clip with new settings.
          Type{" "}
          <code className="rounded-sm bg-vc-soft px-1 py-0.5 font-mono text-[12.5px] text-vc-text">
            /
          </code>{" "}
          for commands, or pick a chip below.
        </p>
      </div>
    </div>
  );
}
