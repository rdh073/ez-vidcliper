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
    <div className="relative min-h-0 flex-1 overflow-hidden bg-vc-bg">
      <div
        ref={containerRef}
        onScroll={handleScroll}
        aria-live="polite"
        aria-relevant="additions text"
        className="vc-scroll h-full overflow-auto px-3 py-4 sm:px-4"
      >
        <div className="mx-auto flex w-full max-w-[760px] flex-col gap-4">
          {messages.map((m) =>
            m.role === "user"
              ? <UserMessage key={m.id} turn={m} />
              : <AssistantMessage key={m.id} turn={m} />
          )}
        </div>
      </div>

      {!stickToBottom && (
        <button
          type="button"
          onClick={jumpToBottom}
          className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-sm border border-vc-borderStrong bg-vc-panel/95 px-3 py-1.5 font-mono text-[11px] uppercase tracking-[0.06em] text-vc-muted shadow-vc backdrop-blur-sm transition hover:text-vc-text"
        >
          latest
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
    <div className="relative min-h-0 flex-1 overflow-hidden bg-vc-bg">
      <div className="vc-scroll h-full overflow-auto px-3 pb-3 pt-5 sm:px-4">
        <div className="mx-auto flex min-h-full w-full max-w-[760px] items-end">
          <div className="relative border-l border-vc-gutterRule pl-4">
            <p className="mb-1 flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.08em] text-vc-accent">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-vc-accent" />
              <span>standby</span>
            </p>
            <p className="max-w-prose text-[14px] leading-[1.6] text-vc-body">
              Ask for a job review, paste a source URL, or open a slash command.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
