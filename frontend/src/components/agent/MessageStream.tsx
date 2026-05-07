import { useCallback, useLayoutEffect, useRef, useState } from "react";

import { UserMessage } from "./UserMessage";
import { AssistantMessage } from "./AssistantMessage";
import type { Message } from "./types";

interface Props {
  messages: Message[];
  isStreaming: boolean;
  onDeferredToolDecision?: (
    toolCallId: string,
    action: "approve" | "deny",
    message?: string,
  ) => void;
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
export function MessageStream({ messages, isStreaming, onDeferredToolDecision }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const contentRef = useRef<HTMLDivElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef(true);
  const programmaticScrollRef = useRef(false);
  const scrollFrameRef = useRef<number | null>(null);
  const [stickToBottom, setStickToBottom] = useState(true);

  const setSticky = useCallback((next: boolean) => {
    stickToBottomRef.current = next;
    setStickToBottom((prev) => (prev === next ? prev : next));
  }, []);

  const scrollToBottom = useCallback(() => {
    const el = containerRef.current;
    if (!el) return;

    el.scrollTop = el.scrollHeight;
    bottomRef.current?.scrollIntoView({ block: "end" });
    programmaticScrollRef.current = true;
    setSticky(true);

    if (scrollFrameRef.current !== null) {
      window.cancelAnimationFrame(scrollFrameRef.current);
    }
    scrollFrameRef.current = window.requestAnimationFrame(() => {
      scrollFrameRef.current = null;
      const current = containerRef.current;
      if (current && stickToBottomRef.current) {
        current.scrollTop = current.scrollHeight;
        bottomRef.current?.scrollIntoView({ block: "end" });
      }
      programmaticScrollRef.current = false;
      setSticky(true);
    });
  }, [setSticky]);

  useLayoutEffect(() => {
    if (!stickToBottomRef.current) return;
    scrollToBottom();
  }, [messages, isStreaming, scrollToBottom]);

  useLayoutEffect(() => {
    const content = contentRef.current;
    if (!content || typeof ResizeObserver === "undefined") return;

    const observer = new ResizeObserver(() => {
      if (stickToBottomRef.current) {
        scrollToBottom();
      }
    });
    observer.observe(content);

    return () => observer.disconnect();
  }, [scrollToBottom]);

  useLayoutEffect(() => () => {
    if (scrollFrameRef.current !== null) {
      window.cancelAnimationFrame(scrollFrameRef.current);
    }
  }, []);

  function handleScroll(e: React.UIEvent<HTMLDivElement>) {
    if (programmaticScrollRef.current) return;
    const t = e.currentTarget;
    const distanceFromBottom = t.scrollHeight - t.scrollTop - t.clientHeight;
    setSticky(distanceFromBottom < 80);
  }

  function jumpToBottom() {
    scrollToBottom();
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
        className="vc-scroll h-full overflow-y-auto overflow-x-hidden px-3 py-4 sm:px-4"
      >
        <div ref={contentRef} className="mx-auto flex w-full max-w-[760px] flex-col gap-4">
          {messages.map((m) =>
            m.role === "user"
              ? <UserMessage key={m.id} turn={m} />
              : (
                <AssistantMessage
                  key={m.id}
                  turn={m}
                  onDeferredToolDecision={onDeferredToolDecision}
                />
              )
          )}
          <div ref={bottomRef} aria-hidden="true" className="h-px" />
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
 * Replaces the prior dashed-border block with a single inline hint.
 */
function EmptyState() {
  return (
    <div className="relative min-h-0 flex-1 overflow-hidden bg-vc-bg">
      <div className="vc-scroll h-full overflow-y-auto overflow-x-hidden px-3 pb-3 pt-5 sm:px-4">
        <div className="mx-auto flex min-h-full w-full max-w-[760px] items-end">
          <div className="relative border-l border-vc-gutterRule pl-4">
            <p className="mb-1 flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.08em] text-vc-accent">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-vc-accent" />
              <span>standby</span>
            </p>
            <p className="max-w-prose text-[14px] leading-[1.6] text-vc-body">
              Ask about jobs, clips, or paste a source URL.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
