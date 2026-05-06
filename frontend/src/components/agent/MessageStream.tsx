import { useEffect, useRef, useState } from "react";

import { UserMessage } from "./UserMessage";
import { AssistantMessage } from "./AssistantMessage";
import type { Message } from "./types";

interface Props {
  messages: Message[];
  isStreaming: boolean;
}

/**
 * Scrollable message stream with auto-scroll-to-bottom that respects user intent:
 * if the user has scrolled up >200px, surface a "scroll to latest" pill instead
 * of hijacking their position.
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
        className="h-full space-y-5 overflow-auto px-5 py-5"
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
          className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full border border-vc-borderStrong bg-vc-raised px-3 py-1 text-[0.7rem] font-medium text-vc-muted shadow-vc transition hover:text-vc-text"
        >
          ↓ Scroll to latest
        </button>
      )}
    </div>
  );
}

function EmptyState() {
  return (
    <div className="flex flex-1 flex-col justify-end px-5 pb-5 text-vc-muted">
      <div className="rounded-xl border border-dashed border-vc-border bg-vc-soft/40 p-4 text-[0.78rem] leading-relaxed">
        <p className="mb-2 font-mono text-[0.62rem] uppercase tracking-[0.18em] text-vc-faint">
          ask anything
        </p>
        <p>
          I can read your jobs, explain why a clip scored low, or rerender a clip
          with different settings. Try one of the chips below or type{" "}
          <code className="rounded bg-vc-bg px-1 py-0.5 font-mono text-vc-text">/</code>{" "}
          for commands.
        </p>
      </div>
    </div>
  );
}
