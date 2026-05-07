/**
 * Agent transport — POST a turn, subscribe to the SSE event stream.
 * Mirrors the existing `api.ts` pattern (Vite proxies `/api/*` → :8000).
 */
import type {
  AgentContextAttachment,
  AgentEvent,
  AgentMultimodalAttachment,
  AgentSession,
  Message,
} from "../components/agent/types";
import type { components } from "./api-schema";

const BASE = import.meta.env.VITE_API_URL ?? "/api";

export type AgentProviderSpec = components["schemas"]["AgentProviderSpec"];
export type AgentProviderCatalog = components["schemas"]["AgentProviderCatalogResponse"];
export type BuiltinToolName = NonNullable<components["schemas"]["CreateAgentSessionRequest"]["builtin_tools"]>[number];

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!r.ok) {
    let detail = await r.text();
    try { detail = JSON.parse(detail).detail ?? detail; } catch { /* */ }
    throw new Error(`${r.status} ${detail}`);
  }
  return (await r.json()) as T;
}

export const agentApi = {
  getProviderCatalog: () =>
    request<AgentProviderCatalog>("/agent/providers"),

  /** Create a new conversation session, optionally bound to a job for context. */
  createSession: (params: {
    jobId?: string | null;
    provider?: string;
    model?: string;
    /** Provider-side built-in tools to enable on this session ("web_search",
     *  "web_fetch"). Validated against the chosen provider's support set. */
    builtinTools?: BuiltinToolName[];
  }) =>
    request<AgentSession>("/agent/sessions", {
      method: "POST",
      body: JSON.stringify({
        job_id: params.jobId ?? null,
        provider: params.provider,
        model: params.model,
        builtin_tools: params.builtinTools && params.builtinTools.length > 0
          ? params.builtinTools
          : null,
      }),
    }),

  getSession: (sessionId: string) =>
    request<{ session: AgentSession; messages: Message[] }>(`/agent/sessions/${sessionId}`),

  /** Submit a user turn. Returns immediately; tokens arrive via subscribeStream. */
  sendMessage: (
    sessionId: string,
    text: string,
    opts: {
      allowTools?: boolean;
      displayText?: string;
      attachments?: AgentMultimodalAttachment[];
      contextAttachments?: AgentContextAttachment[];
    } = {},
  ) =>
    request<{ message_id: number | string }>(`/agent/sessions/${sessionId}/messages`, {
      method: "POST",
      body: JSON.stringify({
        text,
        display_text: opts.displayText?.trim() || undefined,
        allow_tools: Boolean(opts.allowTools),
        attachments: opts.attachments?.length
          ? opts.attachments.map((item) => ({
              kind: item.kind,
              url: item.url || undefined,
              data_base64: item.dataBase64 || undefined,
              media_type: item.mediaType || undefined,
              filename: item.filename || undefined,
            }))
          : undefined,
        context_attachments: opts.contextAttachments?.length
          ? opts.contextAttachments.map((item) => ({
              kind: item.kind,
              title: item.title,
              text: item.text,
              source_id: item.sourceId || undefined,
            }))
          : undefined,
      }),
    }),

  decideDeferredTool: (
    sessionId: string,
    toolCallId: string,
    action: "approve" | "deny",
    message?: string,
  ) =>
    request<{ status: string; tool_call_id: string; decision: string }>(
      `/agent/sessions/${sessionId}/deferred-tools/${encodeURIComponent(toolCallId)}`,
      {
        method: "POST",
        body: JSON.stringify({ action, message }),
      },
    ),

  /**
   * Subscribe to the SSE event stream for a session.
   *
   * Each backend event becomes one `AgentEvent` callback. Returns an unsubscribe fn.
   * Reconnects automatically on transport drop (EventSource default behaviour).
   */
  subscribeStream(
    sessionId: string,
    onEvent: (event: AgentEvent) => void,
    onError?: (e: Event) => void,
  ): () => void {
    const url = `${BASE}/agent/sessions/${sessionId}/stream`;
    const source = new EventSource(url);
    source.onmessage = (e) => {
      try {
        onEvent(JSON.parse(e.data));
      } catch {
        // ignore malformed payload
      }
    };
    if (onError) source.onerror = onError;
    return () => source.close();
  },
};
