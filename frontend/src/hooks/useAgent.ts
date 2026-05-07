/**
 * Agent state machine hook — thin orchestrator over useAgentStore.
 *
 * Owns: SSE subscription lifecycle + reconcile-via-poll recovery.
 * Reads/writes: messages, session, isStreaming, error all live in
 *   useAgentStore so hide/reveal of AgentPanel doesn't lose chat state.
 *
 * Exposes the same shape AgentPanel consumed before the store lift, so the
 * panel and its children didn't have to change.
 */
import { useCallback, useEffect, useRef } from "react";
import { useShallow } from "zustand/react/shallow";

import { agentApi, type BuiltinToolName } from "../lib/agent-api";
import type {
  AgentContextAttachment,
  AgentEvent,
  AgentMultimodalAttachment,
  AgentSession,
  AssistantTurn,
  Message,
  ToolCall,
  UserTurn,
} from "../components/agent/types";
import { agentSessionKey, useAgentStore } from "../store/useAgentStore";

interface UseAgentOptions {
  jobId?: string | null;
  provider?: string;
  model?: string;
  /** Provider-side built-in tools to enable on this session. */
  builtinTools?: BuiltinToolName[];
}

interface UseAgentReturn {
  session: AgentSession | null;
  messages: Message[];
  isStreaming: boolean;
  error: string | null;
  send: (text: string, opts?: {
    allowTools?: boolean;
    displayText?: string;
    attachments?: AgentMultimodalAttachment[];
    contextAttachments?: AgentContextAttachment[];
  }) => Promise<void>;
  decideDeferredTool: (
    toolCallId: string,
    action: "approve" | "deny",
    message?: string,
  ) => Promise<void>;
  newSession: () => Promise<AgentSession>;
}

function nowIso() { return new Date().toISOString(); }

const EMPTY_MESSAGES: Message[] = [];

export function useAgent(opts: UseAgentOptions = {}): UseAgentReturn {
  const key = agentSessionKey(opts);

  // Pull just this slice from the store. useShallow keeps the returned object
  // referentially stable when unrelated keys mutate.
  const slice = useAgentStore(
    useShallow((s) => ({
      session: s.sessions[key]?.session ?? null,
      messages: s.sessions[key]?.messages ?? EMPTY_MESSAGES,
      isStreaming: s.sessions[key]?.isStreaming ?? false,
      error: s.sessions[key]?.error ?? null,
    })),
  );

  // Bound store actions. Selecting them by reference once keeps the
  // dependency arrays of useCallback below stable.
  const setSliceSession = useAgentStore((s) => s.setSliceSession);
  const setSliceMessages = useAgentStore((s) => s.setSliceMessages);
  const setSliceIsStreaming = useAgentStore((s) => s.setSliceIsStreaming);
  const setSliceError = useAgentStore((s) => s.setSliceError);
  const patchLastAssistant = useAgentStore((s) => s.patchLastAssistant);
  const patchSession = useAgentStore((s) => s.patchSession);

  const unsubRef = useRef<(() => void) | null>(null);
  const sessionRequestRef = useRef<Promise<AgentSession> | null>(null);
  const sessionRequestIdRef = useRef(0);
  const activeSendIdRef = useRef(0);
  const isStreamingRef = useRef(false);

  const createSession = useCallback(async () => {
    const requestId = ++sessionRequestIdRef.current;
    setSliceMessages(key, []);
    setSliceError(key, null);
    try {
      const s = await agentApi.createSession({
        jobId: opts.jobId ?? null,
        provider: opts.provider,
        model: opts.model,
        builtinTools: opts.builtinTools,
      });
      if (requestId === sessionRequestIdRef.current) {
        setSliceSession(key, s);
      }
      return s;
    } catch (e) {
      if (requestId === sessionRequestIdRef.current) {
        setSliceError(key, String(e));
      }
      throw e;
    }
  }, [
    key, opts.jobId, opts.provider, opts.model, opts.builtinTools,
    setSliceMessages, setSliceError, setSliceSession,
  ]);

  const ensureSession = useCallback(() => {
    const existing = useAgentStore.getState().sessions[key]?.session ?? null;
    if (existing) return Promise.resolve(existing);
    if (!sessionRequestRef.current) {
      sessionRequestRef.current = createSession().finally(() => {
        sessionRequestRef.current = null;
      });
    }
    return sessionRequestRef.current;
  }, [createSession, key]);

  // Auto-create on mount when this key has no session yet (previous hide/reveal
  // at the same key has one cached → reuse it).
  useEffect(() => {
    ensureSession().catch(() => undefined);
  }, [ensureSession]);

  useEffect(() => {
    isStreamingRef.current = slice.isStreaming;
  }, [slice.isStreaming]);

  // SSE subscription, keyed by session ID. Reconnects when the panel
  // remounts at the same config (hide/reveal) — the backend de-dupes
  // streaming for already-replied user messages so this is idempotent.
  const sessionId = slice.session?.id ?? null;
  useEffect(() => {
    if (!sessionId) return;
    unsubRef.current?.();
    unsubRef.current = agentApi.subscribeStream(
      sessionId,
      (event) => applyEvent(event, key, {
        setSliceMessages,
        setSliceIsStreaming,
        setSliceError,
        patchLastAssistant,
        patchSession,
      }),
      () => setSliceError(key, "connection lost"),
    );
    return () => {
      unsubRef.current?.();
      unsubRef.current = null;
    };
  }, [
    sessionId, key,
    setSliceMessages, setSliceIsStreaming, setSliceError,
    patchLastAssistant, patchSession,
  ]);

  const send = useCallback(async (
    text: string,
    sendOpts: {
      allowTools?: boolean;
      displayText?: string;
      attachments?: AgentMultimodalAttachment[];
      contextAttachments?: AgentContextAttachment[];
    } = {},
  ) => {
    const current = useAgentStore.getState().sessions[key]?.session ?? null;
    if (!current) return;
    if (!text.trim()) return;

    const modelText = text.trim();
    const displayText = sendOpts.displayText?.trim() || modelText;
    const sendId = ++activeSendIdRef.current;
    const userTurn: UserTurn = {
      id: `u_${Date.now()}`,
      role: "user",
      text: displayText,
      attachments: sendOpts.attachments,
      contextAttachments: sendOpts.contextAttachments,
      createdAt: nowIso(),
    };
    setSliceMessages(key, (prev) => [...prev, userTurn, _emptyAssistant()]);
    setSliceIsStreaming(key, true);
    setSliceError(key, null);

    try {
      const response = await agentApi.sendMessage(current.id, modelText, {
        allowTools: sendOpts.allowTools,
        displayText: displayText === modelText ? undefined : displayText,
        attachments: sendOpts.attachments,
        contextAttachments: sendOpts.contextAttachments,
      });
      const persistedUserId = Number(response.message_id);
      if (Number.isFinite(persistedUserId)) {
        void reconcilePersistedReply(current.id, persistedUserId, sendId);
      }
    } catch (e) {
      setSliceError(key, String(e));
      setSliceIsStreaming(key, false);
    }
  }, [key, setSliceMessages, setSliceIsStreaming, setSliceError]);

  const decideDeferredTool = useCallback(async (
    toolCallId: string,
    action: "approve" | "deny",
    message?: string,
  ) => {
    const current = useAgentStore.getState().sessions[key]?.session ?? null;
    if (!current || !toolCallId) return;

    patchLastAssistant(key, (a) => ({
      ...a,
      toolCalls: a.toolCalls.map((t) =>
        t.id === toolCallId
          ? {
              ...t,
              status: action === "approve" ? "running" as const : "error" as const,
              error: action === "deny" ? (message || "Denied by user.") : t.error,
              approval: {
                status: action === "approve" ? "approved" as const : "denied" as const,
                message,
              },
            }
          : t,
      ),
    }));
    setSliceError(key, null);

    try {
      const response = await agentApi.decideDeferredTool(current.id, toolCallId, action, message);
      setSliceIsStreaming(key, response.status === "ready");
    } catch (e) {
      setSliceError(key, String(e));
      setSliceIsStreaming(key, false);
    }
  }, [key, patchLastAssistant, setSliceError, setSliceIsStreaming]);

  // Recovery path: if SSE drops a tokens-out event, this loop catches up by
  // polling getSession and reconciling the local slice with the persisted
  // history. Keyed in the store via setSliceSession + setSliceMessages.
  const reconcilePersistedReply = useCallback(
    async (sessionIdArg: string, userMessageId: number, sendId: number) => {
      const deadline = Date.now() + 30_000;

      while (Date.now() < deadline) {
        await sleep(700);
        if (sendId !== activeSendIdRef.current || !isStreamingRef.current) return;

        try {
          const snapshot = await agentApi.getSession(sessionIdArg);
          if (!hasAssistantAfter(snapshot.messages, userMessageId)) continue;

          setSliceSession(key, snapshot.session);
          setSliceMessages(key, snapshot.messages);
          setSliceError(key, null);
          setSliceIsStreaming(key, false);
          return;
        } catch {
          // SSE is still the primary path; polling is recovery only.
        }
      }
    },
    [key, setSliceSession, setSliceMessages, setSliceError, setSliceIsStreaming],
  );

  return {
    session: slice.session,
    messages: slice.messages,
    isStreaming: slice.isStreaming,
    error: slice.error,
    send,
    decideDeferredTool,
    newSession: createSession,
  };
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

interface ApplyEventCtx {
  setSliceMessages: ReturnType<typeof useAgentStore.getState>["setSliceMessages"];
  setSliceIsStreaming: ReturnType<typeof useAgentStore.getState>["setSliceIsStreaming"];
  setSliceError: ReturnType<typeof useAgentStore.getState>["setSliceError"];
  patchLastAssistant: ReturnType<typeof useAgentStore.getState>["patchLastAssistant"];
  patchSession: ReturnType<typeof useAgentStore.getState>["patchSession"];
}

function applyEvent(event: AgentEvent, key: string, ctx: ApplyEventCtx) {
  switch (event.type) {
    case "token":
      ctx.patchLastAssistant(key, (a) => ({ ...a, text: a.text + asString(event.text) }));
      return;

    case "tool_call": {
      const toolCall = normalizeToolCall(event.toolCall);
      if (!toolCall) return;
      ctx.patchLastAssistant(key, (a) => ({
        ...a,
        toolCalls: upsertToolCall(a.toolCalls, toolCall),
      }));
      return;
    }

    case "tool_result":
      ctx.patchLastAssistant(key, (a) => ({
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
      }));
      return;

    case "tool_error":
      ctx.patchLastAssistant(key, (a) => ({
        ...a,
        toolCalls: a.toolCalls.map((t) =>
          t.id === event.toolCallId
            ? { ...t, status: "error" as const, error: asString(event.error) || "Tool failed" }
            : t,
        ),
      }));
      return;

    case "deferred_tool_request":
      ctx.patchLastAssistant(key, (a) => ({
        ...a,
        toolCalls: applyDeferredApprovals(a.toolCalls, event.approvals),
      }));
      return;

    case "tokens_used":
      ctx.patchSession(key, (s) => ({
        ...s,
        tokensIn: s.tokensIn + (asOptionalNumber(event.in) ?? 0),
        tokensOut: s.tokensOut + (asOptionalNumber(event.out) ?? 0),
        costUsd: s.costUsd + (asOptionalNumber(event.costUsd) ?? 0),
      }));
      return;

    case "done":
      ctx.patchLastAssistant(key, (a) => ({ ...a, status: "done" as const }));
      ctx.setSliceIsStreaming(key, false);
      return;

    case "error":
      ctx.setSliceError(key, asString(event.error) || "Agent stream error");
      ctx.patchLastAssistant(key, (a) => ({
        ...a,
        status: "error" as const,
        error: asString(event.error) || "Agent stream error",
      }));
      ctx.setSliceIsStreaming(key, false);
      return;
  }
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
    status: normalizeToolStatus(value.status),
    error: asOptionalString(value.error),
    approval: normalizeApproval(value.approval),
  };
}

function upsertToolCall(calls: ToolCall[], next: ToolCall): ToolCall[] {
  const index = calls.findIndex((call) => call.id === next.id);
  if (index === -1) return [...calls, next];
  const copy = calls.slice();
  copy[index] = {
    ...copy[index],
    ...next,
    approval: copy[index].approval?.status === "denied"
      ? copy[index].approval
      : next.approval ?? copy[index].approval,
  };
  return copy;
}

function applyDeferredApprovals(calls: ToolCall[], approvals: unknown): ToolCall[] {
  if (!Array.isArray(approvals)) return calls;
  return approvals.reduce<ToolCall[]>((acc, raw) => {
    const toolCall = normalizeToolCall(raw);
    if (!toolCall) return acc;
    return upsertToolCall(acc, {
      ...toolCall,
      status: "pending_approval",
      approval: { status: "pending" },
    });
  }, calls);
}

function normalizeToolStatus(value: unknown): ToolCall["status"] {
  return value === "done" || value === "error" || value === "pending_approval"
    ? value
    : "running";
}

function normalizeApproval(value: unknown): ToolCall["approval"] | undefined {
  if (!isRecord(value)) return undefined;
  const status = value.status;
  if (status !== "pending" && status !== "approved" && status !== "denied") return undefined;
  return {
    status,
    message: asOptionalString(value.message),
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

function hasAssistantAfter(messages: Message[], userMessageId: number): boolean {
  return messages.some((message) =>
    message.role === "assistant" && numericMessageId(message.id) > userMessageId
  );
}

function numericMessageId(id: string): number {
  const match = /^[au]_(\d+)$/.exec(id);
  if (!match) return 0;
  return Number(match[1]) || 0;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function asOptionalNumber(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}
