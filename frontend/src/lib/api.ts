/**
 * Backend client. Defaults to /api which Vite proxies to FastAPI on :8000.
 * Override with VITE_API_URL for production builds.
 */
import type {
  BrandTemplate,
  Clip,
  CreateJobRequest,
  Job,
  JobDetail,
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
    request<{ job_id: string; status_url: string; events_url: string }>(
      "/jobs",
      { method: "POST", body: JSON.stringify(body) },
    ),

  listJobs: (limit = 50) => request<{ jobs: Job[] }>(`/jobs?limit=${limit}`),

  getJob: (id: string, sort: SortMode = "score") =>
    request<JobDetail>(`/jobs/${id}?sort=${sort}`),

  patchClip: (id: number, body: Partial<Clip>) =>
    request<Clip>(`/clips/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  reactToClip: (id: number, liked: boolean | null) =>
    request<Clip>(`/clips/${id}/reaction`, {
      method: "POST",
      body: JSON.stringify({ liked }),
    }),

  rerenderClip: (id: number) =>
    request<{ clip_id: number; status: string }>(
      `/clips/${id}/rerender`,
      { method: "POST" },
    ),

  clipFileUrl: (id: number, kind: "mp4" | "srt") =>
    `${BASE}/clips/${id}/file?kind=${kind}`,

  // ── Brand templates ────────────────────────────────────────────────────────

  listTemplates: () =>
    request<{ templates: BrandTemplate[] }>("/brand-templates"),

  createTemplate: (body: Partial<BrandTemplate> & { name: string }) =>
    request<BrandTemplate>("/brand-templates", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  patchTemplate: (id: number, body: Partial<BrandTemplate>) =>
    request<BrandTemplate>(`/brand-templates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  deleteTemplate: (id: number) =>
    fetch(`${BASE}/brand-templates/${id}`, { method: "DELETE" }).then(
      (r) => { if (!r.ok && r.status !== 204) throw new Error(`${r.status}`); },
    ),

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
};
