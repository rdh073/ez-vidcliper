/**
 * Agent state machine hook.
 *
 * Owns: messages, in-flight assistant turn, accumulated tokens/cost, error.
 * Exposes: send(text), abort(), session metadata, message list.
 *
 * Wraps the SSE subscription so the component tree just consumes message state.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { agentApi } from "../lib/agent-api";
import type {
  AgentEvent,
  AgentSession,
  AssistantTurn,
  Message,
  ToolCall,
  UserTurn,
} from "../components/agent/types";

interface UseAgentOptions {
  jobId?: string | null;
  provider?: string;
  model?: string;
}

interface UseAgentReturn {
  session: AgentSession | null;
  messages: Message[];
  isStreaming: boolean;
  error: string | null;
  send: (text: string) => Promise<void>;
  newSession: () => Promise<void>;
}

function nowIso() { return new Date().toISOString(); }

export function useAgent(opts: UseAgentOptions = {}): UseAgentReturn {
  const [session, setSession] = useState<AgentSession | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const unsubRef = useRef<(() => void) | null>(null);

  const startSession = useCallback(async () => {
    setMessages([]);
    setError(null);
    try {
      const s = await agentApi.createSession({
        jobId: opts.jobId ?? null,
        provider: opts.provider,
        model: opts.model,
      });
      setSession(s);
      return s;
    } catch (e) {
      setError(String(e));
      throw e;
    }
  }, [opts.jobId, opts.provider, opts.model]);

  // Auto-create on mount
  useEffect(() => {
    let cancelled = false;
    if (!session) {
      startSession().catch(() => undefined).then(() => {
        if (cancelled) return;
      });
    }
    return () => { cancelled = true; };
  }, [session, startSession]);

  // SSE subscription bound to session
  useEffect(() => {
    if (!session) return;
    unsubRef.current?.();
    unsubRef.current = agentApi.subscribeStream(
      session.id,
      (event) => applyEvent(event, setMessages, setIsStreaming, setError, setSession),
      () => setError("connection lost"),
    );
    return () => {
      unsubRef.current?.();
      unsubRef.current = null;
    };
  }, [session]);

  const send = useCallback(async (text: string) => {
    if (!session) return;
    if (!text.trim()) return;

    const userTurn: UserTurn = {
      id: `u_${Date.now()}`,
      role: "user",
      text: text.trim(),
      createdAt: nowIso(),
    };
    setMessages((prev) => [...prev, userTurn, _emptyAssistant()]);
    setIsStreaming(true);
    setError(null);

    try {
      await agentApi.sendMessage(session.id, text.trim());
    } catch (e) {
      setError(String(e));
      setIsStreaming(false);
    }
  }, [session]);

  return { session, messages, isStreaming, error, send, newSession: startSession };
}

// ── helpers ──────────────────────────────────────────────────────────────────

function _emptyAssistant(): AssistantTurn {
  return {
    id: `a_${Date.now()}`,
    role: "assistant",
    text: "",
    toolCalls: [],
    status: "streaming",
    createdAt: nowIso(),
  };
}

function applyEvent(
  event: AgentEvent,
  setMessages: React.Dispatch<React.SetStateAction<Message[]>>,
  setIsStreaming: React.Dispatch<React.SetStateAction<boolean>>,
  setError: React.Dispatch<React.SetStateAction<string | null>>,
  setSession: React.Dispatch<React.SetStateAction<AgentSession | null>>,
) {
  switch (event.type) {
    case "token":
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({ ...a, text: a.text + event.text })));
      return;

    case "tool_call":
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({
        ...a,
        toolCalls: [...a.toolCalls, event.toolCall],
      })));
      return;

    case "tool_result":
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({
        ...a,
        toolCalls: a.toolCalls.map((t) =>
          t.id === event.toolCallId
            ? { ...t, status: "done" as const, resultJson: event.resultJson, latencyMs: event.latencyMs, costUsd: event.costUsd }
            : t,
        ),
      })));
      return;

    case "tool_error":
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({
        ...a,
        toolCalls: a.toolCalls.map((t) =>
          t.id === event.toolCallId
            ? { ...t, status: "error" as const, error: event.error }
            : t,
        ),
      })));
      return;

    case "tokens_used":
      setSession((s) =>
        s ? { ...s, tokensIn: s.tokensIn + event.in, tokensOut: s.tokensOut + event.out, costUsd: s.costUsd + event.costUsd } : s,
      );
      return;

    case "done":
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({ ...a, status: "done" as const })));
      setIsStreaming(false);
      return;

    case "error":
      setError(event.error);
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({
        ...a,
        status: "error" as const,
        error: event.error,
      })));
      setIsStreaming(false);
      return;
  }
}

function _patchLastAssistant(
  messages: Message[],
  fn: (a: AssistantTurn) => AssistantTurn,
): Message[] {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.role === "assistant") {
      const copy = messages.slice();
      copy[i] = fn(m);
      return copy;
    }
  }
  return messages;
}
