/**
 * Agent assistant store.
 *
 * Two slices in one store:
 *
 *   1. **Config** (`provider`, `model`, `builtinTools`, `selectionTouched`) —
 *      persisted to localStorage so reload preserves the chosen agent config.
 *      `selectionTouched` is intentionally *not* persisted: it's the "user
 *      manually touched the switcher" flag that the catalog effect uses to
 *      decide whether to auto-fill a default. Reload should let the catalog
 *      pick a default again.
 *
 *   2. **Sessions** — `Record<key, { session, messages, isStreaming, error }>`
 *      where `key = agentSessionKey({jobId, provider, model, builtinTools})`.
 *      In-memory only: hide/reveal at the same key preserves the chat
 *      (the original bug), but reload starts a fresh session so we don't
 *      maintain stale conversations across page lifetimes. The backend's
 *      `agent_messages` table is the canonical history if a future
 *      "Resume conversation" feature ever wants it.
 *
 * The companion `useAgent` hook in hooks/useAgent.ts owns the SSE
 * subscription + reconcile-via-poll side effects and pushes/pulls all state
 * through this store so the AgentPanel return shape stays unchanged.
 */
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";

import type { BuiltinToolName } from "../lib/agent-api";
import type {
  AgentContextAttachment,
  AgentSession,
  AssistantTurn,
  Message,
} from "../components/agent/types";

export interface AgentSessionSlice {
  session: AgentSession | null;
  messages: Message[];
  isStreaming: boolean;
  error: string | null;
}

const EMPTY_SLICE: AgentSessionSlice = {
  session: null,
  messages: [],
  isStreaming: false,
  error: null,
};

interface AgentStoreState {
  // ── config (persisted) ────────────────────────────────────────────────────
  provider: string;
  model: string;
  builtinTools: BuiltinToolName[];

  // ── transient (in-memory) ─────────────────────────────────────────────────
  selectionTouched: boolean;
  draftContextAttachments: AgentContextAttachment[];
  sessions: Record<string, AgentSessionSlice>;

  // ── config setters ────────────────────────────────────────────────────────
  setConfig: (cfg: {
    provider: string;
    model: string;
    builtinTools: BuiltinToolName[];
  }) => void;
  setSelectionTouched: (touched: boolean) => void;
  addDraftContextAttachment: (attachment: AgentContextAttachment) => void;
  removeDraftContextAttachment: (id: string) => void;
  clearDraftContextAttachments: () => void;

  // ── per-key session-state setters ─────────────────────────────────────────
  getSlice: (key: string) => AgentSessionSlice;
  setSliceSession: (key: string, session: AgentSession | null) => void;
  setSliceMessages: (
    key: string,
    next: Message[] | ((prev: Message[]) => Message[]),
  ) => void;
  setSliceIsStreaming: (key: string, val: boolean) => void;
  setSliceError: (key: string, err: string | null) => void;
  patchLastAssistant: (
    key: string,
    fn: (a: AssistantTurn) => AssistantTurn,
  ) => void;
  patchSession: (key: string, fn: (s: AgentSession) => AgentSession) => void;
  resetSlice: (key: string) => void;
}

function readSlice(state: AgentStoreState, key: string): AgentSessionSlice {
  return state.sessions[key] ?? EMPTY_SLICE;
}

function writeSlice(
  state: AgentStoreState,
  key: string,
  patch: Partial<AgentSessionSlice> | ((prev: AgentSessionSlice) => AgentSessionSlice),
): Pick<AgentStoreState, "sessions"> {
  const prev = readSlice(state, key);
  const next = typeof patch === "function" ? patch(prev) : { ...prev, ...patch };
  return { sessions: { ...state.sessions, [key]: next } };
}

export const useAgentStore = create<AgentStoreState>()(
  persist(
    (set, get) => ({
      provider: "auto",
      model: "",
      builtinTools: [],
      selectionTouched: false,
      draftContextAttachments: [],
      sessions: {},

      setConfig: ({ provider, model, builtinTools }) =>
        set({ provider, model, builtinTools }),

      setSelectionTouched: (selectionTouched) => set({ selectionTouched }),

      addDraftContextAttachment: (attachment) =>
        set((s) => {
          const deduped = s.draftContextAttachments.filter((item) => item.id !== attachment.id);
          return { draftContextAttachments: [...deduped, attachment].slice(-8) };
        }),

      removeDraftContextAttachment: (id) =>
        set((s) => ({
          draftContextAttachments: s.draftContextAttachments.filter((item) => item.id !== id),
        })),

      clearDraftContextAttachments: () => set({ draftContextAttachments: [] }),

      getSlice: (key) => readSlice(get(), key),

      setSliceSession: (key, session) =>
        set((s) => writeSlice(s, key, { session })),

      setSliceMessages: (key, next) =>
        set((s) =>
          writeSlice(s, key, (prev) => ({
            ...prev,
            messages: typeof next === "function" ? next(prev.messages) : next,
          })),
        ),

      setSliceIsStreaming: (key, val) =>
        set((s) => writeSlice(s, key, { isStreaming: val })),

      setSliceError: (key, err) =>
        set((s) => writeSlice(s, key, { error: err })),

      patchLastAssistant: (key, fn) =>
        set((s) =>
          writeSlice(s, key, (prev) => {
            for (let i = prev.messages.length - 1; i >= 0; i--) {
              const m = prev.messages[i];
              if (m.role === "assistant") {
                const copy = prev.messages.slice();
                copy[i] = fn(m);
                return { ...prev, messages: copy };
              }
            }
            return prev;
          }),
        ),

      patchSession: (key, fn) =>
        set((s) =>
          writeSlice(s, key, (prev) =>
            prev.session ? { ...prev, session: fn(prev.session) } : prev,
          ),
        ),

      resetSlice: (key) =>
        set((s) => ({ sessions: { ...s.sessions, [key]: EMPTY_SLICE } })),
    }),
    {
      name: "vidcliper-agent-config",
      storage: createJSONStorage(() => localStorage),
      // Only persist the user's agent config — never the session list or
      // messages. Sessions are re-created on demand; the backend's
      // agent_messages table is the canonical history if a future feature
      // wants to resume across reloads.
      partialize: (state) => ({
        provider: state.provider,
        model: state.model,
        builtinTools: state.builtinTools,
      }),
      version: 1,
    },
  ),
);

/**
 * Cache key for a session slice. Matches the React `key` AgentPanel uses in
 * App.tsx — touching any of these inputs effectively starts a new chat
 * (which is what users expect: switching providers / models is a deliberate
 * "I want a fresh assistant" gesture, not a "preserve my history" one).
 */
export function agentSessionKey(opts: {
  jobId?: string | null;
  provider?: string;
  model?: string;
  builtinTools?: BuiltinToolName[];
}): string {
  const provider = opts.provider ?? "auto";
  const model = opts.model ?? "";
  const tools = (opts.builtinTools ?? []).slice().sort().join(",");
  const jobId = opts.jobId ?? "null";
  return `${jobId}::${provider}::${model}::${tools}`;
}
