/**
 * Agent transport — POST a turn, subscribe to the SSE event stream.
 * Mirrors the existing `api.ts` pattern (Vite proxies `/api/*` → :8000).
 */
import type { AgentEvent, AgentSession, Message } from "../components/agent/types";

const BASE = import.meta.env.VITE_API_URL ?? "/api";

export interface AgentProviderSpec {
  id: string;
  label: string;
  default_model: string;
  models: string[];
}

export interface AgentProviderCatalog {
  default_provider: string;
  default_model: string;
  providers: AgentProviderSpec[];
}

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
  createSession: (params: { jobId?: string | null; provider?: string; model?: string }) =>
    request<AgentSession>("/agent/sessions", {
      method: "POST",
      body: JSON.stringify({
        job_id: params.jobId ?? null,
        provider: params.provider,
        model: params.model,
      }),
    }),

  getSession: (sessionId: string) =>
    request<{ session: AgentSession; messages: Message[] }>(`/agent/sessions/${sessionId}`),

  /** Submit a user turn. Returns immediately; tokens arrive via subscribeStream. */
  sendMessage: (sessionId: string, text: string, opts: { allowTools?: boolean } = {}) =>
    request<{ message_id: string }>(`/agent/sessions/${sessionId}/messages`, {
      method: "POST",
      body: JSON.stringify({ text, allow_tools: Boolean(opts.allowTools) }),
    }),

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
