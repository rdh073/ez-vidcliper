/**
 * Backend client. Defaults to /api which Vite proxies to FastAPI on :8000.
 * Override with VITE_API_URL for production builds.
 */
import type {
  BrandTemplatePatch,
  BrandTemplateRequest,
  BrandTemplate,
  BrollAsset,
  BrollAssetRegister,
  Clip,
  ClipPatchRequest,
  ClipReactionRequest,
  CreateJobRequest,
  CreateJobResponse,
  Job,
  JobDetail,
  PexelsResult,
  PexelsSearchRequest,
  PromptRefineRequest,
  PromptRefineResponse,
  ProgressEvent,
  SortMode,
} from "../types";

const BASE = import.meta.env.VITE_API_URL ?? "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!r.ok) {
    let detail = await r.text();
    try {
      detail = JSON.parse(detail).detail ?? detail;
    } catch {
      // not JSON
    }
    throw new Error(`${r.status} ${detail}`);
  }
  return (await r.json()) as T;
}

export const api = {
  health: () => request<{ status: string }>("/health"),

  createJob: (body: CreateJobRequest) =>
    request<CreateJobResponse>(
      "/jobs",
      { method: "POST", body: JSON.stringify(body) },
    ),

  refinePrompt: (body: PromptRefineRequest) =>
    request<PromptRefineResponse>("/agent/refine-prompt", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  uploadSource: async (
    file: File,
    onProgress?: (loaded: number, total: number) => void,
  ): Promise<{ path: string; filename: string; size: number }> => {
    // Use XHR rather than fetch so we can track upload progress events,
    // which fetch + ReadableStream doesn't expose for request bodies.
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${BASE}/jobs/upload`);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(e.loaded, e.total);
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(JSON.parse(xhr.responseText));
          } catch {
            reject(new Error("malformed upload response"));
          }
        } else {
          let detail = xhr.responseText;
          try { detail = JSON.parse(detail).detail ?? detail; } catch { /* ignore */ }
          reject(new Error(`${xhr.status} ${detail}`));
        }
      };
      xhr.onerror = () => reject(new Error("upload network error"));
      const fd = new FormData();
      fd.append("file", file);
      xhr.send(fd);
    });
  },

  listJobs: (limit = 50) => request<{ jobs: Job[] }>(`/jobs?limit=${limit}`),

  getJob: (id: string, sort: SortMode = "score") =>
    request<JobDetail>(`/jobs/${id}?sort=${sort}`),

  patchClip: (id: number, body: ClipPatchRequest) =>
    request<Clip>(`/clips/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  reactToClip: (id: number, liked: ClipReactionRequest["liked"]) =>
    request<Clip>(`/clips/${id}/reaction`, {
      method: "POST",
      body: JSON.stringify({ liked }),
    }),

  rerenderClip: (id: number) =>
    request<{ clip_id: number; status: string }>(
      `/clips/${id}/rerender`,
      { method: "POST" },
    ),

  clipFileUrl: (id: number, kind: "mp4" | "srt" | "thumb") =>
    `${BASE}/clips/${id}/file?kind=${kind}`,

  // ── Brand templates ────────────────────────────────────────────────────────

  listTemplates: () =>
    request<{ templates: BrandTemplate[] }>("/brand-templates"),

  createTemplate: (body: BrandTemplateRequest) =>
    request<BrandTemplate>("/brand-templates", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  patchTemplate: (id: number, body: BrandTemplatePatch) =>
    request<BrandTemplate>(`/brand-templates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  deleteTemplate: (id: number) =>
    fetch(`${BASE}/brand-templates/${id}`, { method: "DELETE" }).then(
      (r) => { if (!r.ok && r.status !== 204) throw new Error(`${r.status}`); },
    ),

  // ── B-roll assets (Phase 7) ────────────────────────────────────────────────

  listBroll: () => request<{ assets: BrollAsset[] }>("/broll"),

  registerBroll: (body: BrollAssetRegister) =>
    request<BrollAsset>("/broll", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  uploadBroll: async (name: string, file: File): Promise<BrollAsset> => {
    const fd = new FormData();
    fd.append("name", name);
    fd.append("file", file);
    const r = await fetch(`${BASE}/broll/upload`, { method: "POST", body: fd });
    if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
    return (await r.json()) as BrollAsset;
  },

  deleteBroll: (id: number) =>
    fetch(`${BASE}/broll/${id}`, { method: "DELETE" }).then(
      (r) => { if (!r.ok && r.status !== 204) throw new Error(`${r.status}`); },
    ),

  searchPexels: (query: string, opts?: {
    per_page?: PexelsSearchRequest["per_page"];
    orientation?: PexelsSearchRequest["orientation"];
  }) =>
    request<{ query: string; results: PexelsResult[] }>("/broll/search/pexels", {
      method: "POST",
      body: JSON.stringify({ query, ...opts }),
    }),

  /** Subscribe to live job progress via SSE. Returns an unsubscribe fn. */
  subscribeProgress(
    jobId: string,
    onEvent: (event: ProgressEvent) => void,
    onError?: (error: Event) => void,
  ): () => void {
    const url = `${BASE}/jobs/${jobId}/events`;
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

  // ── Settings (resolved env state, runtime patches) ─────────────────────────
  getSettings: () => request<SettingsResponse>("/settings"),
  patchSettings: (patch: Record<string, string | null>) =>
    request<SettingsPatchResponse>("/settings", {
      method: "PATCH",
      body: JSON.stringify({ patch }),
    }),
};

export interface SettingsEntry {
  key: string;
  set: boolean;
  value: string | null;
  preview?: string;   // present for secrets when set
  secret: boolean;
  editable: boolean;  // false for storage paths / claude creds (restart-required)
  /** Human-friendly title (e.g. "Anthropic API key" instead of
   *  ANTHROPIC_API_KEY). Falls back to the env-var name when missing. */
  label?: string;
  /** One-line plain-English explanation of what this setting controls
   *  and why a user would touch it. */
  description?: string;
  /** Closed-set enum values when the key has a fixed vocabulary
   *  (e.g. CLIPER_LLM_PROVIDER, CLIPER_TRANSCRIBER). Frontend renders
   *  these as a <select> instead of a free-text input.
   *
   *  Mixed-shape: either a plain string (single ungrouped list) or
   *  an object {value, kind} where kind is "local" | "external" — the
   *  latter triggers <optgroup>-style rendering so users see the
   *  local-vs-external trust trade at a glance. */
  options?: Array<string | SettingsOption>;
  /** Render hint. "datalist" produces a searchable <input list="..."> +
   *  <datalist> so users can filter-as-you-type AND fall back to a
   *  custom value the catalog doesn't know about (rare languages,
   *  custom HuggingFace model tags). Default = strict <select>. */
  input?: "select" | "datalist";
}

export interface SettingsOption {
  value: string;
  kind?: "local" | "external";
  /** Set when the option's required env key isn't filled in. The frontend
   *  only surfaces these for the currently-resolved value (so the user
   *  can see what's configured-but-broken); other unconfigured options
   *  are filtered out by the backend before they reach the response. */
  unconfigured?: string;
  /** Display text for the option in dropdowns. Used by the language
   *  datalist to render "id — Indonesian" while still saving "id" as
   *  the value. Falls back to the value when missing. */
  label?: string;
}

export interface SettingsHealthSlice {
  selected: string;       // resolved name (e.g. "gemini" / "groq")
  ready: boolean;         // true when every required key is set
  missing: string[];      // env keys still needed when not ready
  explicit: boolean;      // true when the user has set CLIPER_LLM_PROVIDER / CLIPER_TRANSCRIBER
}

export interface SettingsHealth {
  llm_provider: SettingsHealthSlice;
  transcriber: SettingsHealthSlice;
}

/** Conditional visibility rules: a row is shown only when each
 *  dependency-key's value is in the allowed-values list. */
export type SettingsRelevance = Record<string, Record<string, string[]>>;

export interface SettingsResponse {
  sections: Record<string, SettingsEntry[]>;
  health: SettingsHealth;
  allowed_patch_keys: string[];
  relevance: SettingsRelevance;
  /** Map model-key → provider-key. Tells the UI that CLIPER_LLM_MODEL's
   *  option list is driven by CLIPER_LLM_PROVIDER's value (drafted or
   *  resolved). Empty/missing entry = free-text input. */
  model_key_links: Record<string, string>;
  /** `{provider_id: [model_id, ...]}` curated model lists. Used to
   *  populate the model dropdown for whichever provider is selected.
   *  Live-fetched for openai / gemini / openrouter; static for others. */
  models_by_provider: Record<string, string[]>;
}

export interface SettingsPatchResponse extends SettingsResponse {
  applied: string[];
}
