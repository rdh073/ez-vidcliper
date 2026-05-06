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
  send: (text: string, opts?: { allowTools?: boolean }) => Promise<void>;
  newSession: () => Promise<AgentSession>;
}

function nowIso() { return new Date().toISOString(); }

export function useAgent(opts: UseAgentOptions = {}): UseAgentReturn {
  const [session, setSession] = useState<AgentSession | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const unsubRef = useRef<(() => void) | null>(null);
  const sessionRequestRef = useRef<Promise<AgentSession> | null>(null);
  const sessionRequestIdRef = useRef(0);

  const createSession = useCallback(async () => {
    const requestId = ++sessionRequestIdRef.current;
    setMessages([]);
    setError(null);
    try {
      const s = await agentApi.createSession({
        jobId: opts.jobId ?? null,
        provider: opts.provider,
        model: opts.model,
      });
      if (requestId === sessionRequestIdRef.current) {
        setSession(s);
      }
      return s;
    } catch (e) {
      if (requestId === sessionRequestIdRef.current) {
        setError(String(e));
      }
      throw e;
    }
  }, [opts.jobId, opts.provider, opts.model]);

  const ensureSession = useCallback(() => {
    if (session) return Promise.resolve(session);
    if (!sessionRequestRef.current) {
      sessionRequestRef.current = createSession().finally(() => {
        sessionRequestRef.current = null;
      });
    }
    return sessionRequestRef.current;
  }, [createSession, session]);

  // Auto-create on mount
  useEffect(() => {
    ensureSession().catch(() => undefined);
  }, [ensureSession]);

  // Keep the SSE subscription keyed by ID. Token usage updates mutate the
  // session object; using the full object here would reconnect after turns.
  const sessionId = session?.id ?? null;
  useEffect(() => {
    if (!sessionId) return;
    unsubRef.current?.();
    unsubRef.current = agentApi.subscribeStream(
      sessionId,
      (event) => applyEvent(event, setMessages, setIsStreaming, setError, setSession),
      () => setError("connection lost"),
    );
    return () => {
      unsubRef.current?.();
      unsubRef.current = null;
    };
  }, [sessionId]);

  const send = useCallback(async (text: string, opts: { allowTools?: boolean } = {}) => {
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
      await agentApi.sendMessage(session.id, text.trim(), opts);
    } catch (e) {
      setError(String(e));
      setIsStreaming(false);
    }
  }, [session]);

  return { session, messages, isStreaming, error, send, newSession: createSession };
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
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({ ...a, text: a.text + asString(event.text) })));
      return;

    case "tool_call": {
      const toolCall = normalizeToolCall(event.toolCall);
      if (!toolCall) return;
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({
        ...a,
        toolCalls: [...a.toolCalls, toolCall],
      })));
      return;
    }

    case "tool_result":
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({
        ...a,
        toolCalls: a.toolCalls.map((t) =>
          t.id === event.toolCallId
            ? {
                ...t,
                status: "done" as const,
                resultJson: asString(event.resultJson),
                latencyMs: asOptionalNumber(event.latencyMs),
                costUsd: asOptionalNumber(event.costUsd),
              }
            : t,
        ),
      })));
      return;

    case "tool_error":
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({
        ...a,
        toolCalls: a.toolCalls.map((t) =>
          t.id === event.toolCallId
            ? { ...t, status: "error" as const, error: asString(event.error) || "Tool failed" }
            : t,
        ),
      })));
      return;

    case "tokens_used":
      setSession((s) =>
        s ? {
          ...s,
          tokensIn: s.tokensIn + (asOptionalNumber(event.in) ?? 0),
          tokensOut: s.tokensOut + (asOptionalNumber(event.out) ?? 0),
          costUsd: s.costUsd + (asOptionalNumber(event.costUsd) ?? 0),
        } : s,
      );
      return;

    case "done":
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({ ...a, status: "done" as const })));
      setIsStreaming(false);
      return;

    case "error":
      setError(asString(event.error) || "Agent stream error");
      setMessages((prev) => _patchLastAssistant(prev, (a) => ({
        ...a,
        status: "error" as const,
        error: asString(event.error) || "Agent stream error",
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

function normalizeToolCall(value: unknown): ToolCall | null {
  if (!isRecord(value)) return null;
  const id = asString(value.id);
  const name = asString(value.name);
  if (!id || !name) return null;

  return {
    id,
    name,
    argsJson: asString(value.argsJson) || "{}",
    resultJson: asOptionalString(value.resultJson),
    latencyMs: asOptionalNumber(value.latencyMs),
    costUsd: asOptionalNumber(value.costUsd),
    status: value.status === "done" || value.status === "error" ? value.status : "running",
    error: asOptionalString(value.error),
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function asOptionalString(value: unknown): string | undefined {
  return typeof value === "string" ? value : undefined;
}

function asOptionalNumber(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}
