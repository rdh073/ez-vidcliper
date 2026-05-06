/**
 * Hand-written domain types for the dashboard.
 *
 * The authoritative request/response contract lives in
 * ``frontend/src/lib/api-schema.ts`` — auto-generated from the FastAPI app's
 * OpenAPI document via ``npm run gen:types``. When you add or change a
 * Pydantic model in ``backend/schemas.py``, regenerate the schema file so
 * any field drift becomes a TypeScript error here, not a runtime 422.
 *
 * The types below are kept as ergonomic aliases / extras the dashboard uses
 * outside the wire shape. Migrate them to api-schema.ts when convenient.
 */
import type { components } from "./lib/api-schema";

type Schemas = components["schemas"];

export type CreateJobRequest = Schemas["CreateJobRequest"];
export type CreateJobResponse = Schemas["CreateJobResponse"];
export type PromptRefineRequest = Schemas["AgentPromptRefineRequest"];
export type PromptRefineResponse = Schemas["AgentPromptRefineResponse"];
export type ClipPatchRequest = Schemas["ClipPatchRequest"];
export type ClipReactionRequest = Schemas["ClipReactionRequest"];
export type BrandTemplateRequest = Schemas["BrandTemplateRequest"];
export type BrandTemplatePatch = Schemas["BrandTemplatePatch"];
export type BrollAssetRegister = Schemas["BrollAssetRegister"];
export type PexelsSearchRequest = Schemas["PexelsSearchRequest"];

export type ReframeMode = CreateJobRequest["reframe"];
export type AspectRatio = CreateJobRequest["aspect_ratio"];
export type Tracker = CreateJobRequest["tracker"];
export type SortMode = "chrono" | "score";
export type Transcriber = NonNullable<CreateJobRequest["transcriber"]>;
export type LlmProvider = NonNullable<CreateJobRequest["llm_provider"]>;
export type LogoPosition =
  | "top-left" | "top-right" | "bottom-left" | "bottom-right";

export interface BrandTemplate {
  id: number;
  name: string;
  caption_font_name: string;
  caption_font_size_pct: number;
  caption_primary_color: string;
  caption_secondary_color: string;
  caption_outline_color: string;
  caption_outline_width: number;
  caption_shadow_color: string;
  caption_margin_v_pct: number;
  hook_font_size_pct: number;
  hook_box_alpha: number;
  // Phase 4 — logo / CTA / intro / outro
  logo_path: string;
  logo_position: LogoPosition;
  logo_scale_pct: number;
  logo_opacity: number;
  cta_text: string;
  cta_duration_s: number;
  intro_path: string;
  outro_path: string;
  created_at: string;
  updated_at: string;
}

export type JobSettings = Partial<CreateJobRequest> & {
  num_clips: number;
  min_dur: number;
  max_dur: number;
  reframe: ReframeMode;
  karaoke: boolean;
  hook_overlay: boolean;
};

export interface Job {
  id: string;
  source: string;
  status: "queued" | "processing" | "completed" | "failed";
  progress: number;
  message: string;
  error: string | null;
  settings: JobSettings;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  clip_count?: number;
}

export interface BrollPlacement {
  asset_id?: number;
  asset_path: string;
  start_t: number;
  end_t: number;
  opacity?: number;
  scale_pct?: number;
}

export interface BrollAsset {
  id: number;
  name: string;
  source_type: "upload" | "url" | "pexels";
  source_path: string;
  source_url: string;
  duration: number;
  width: number;
  height: number;
  keywords: string;
  created_at: string;
  updated_at: string;
}

export interface PexelsResult {
  id: number;
  duration: number;
  width: number;
  height: number;
  thumbnail: string;
  preview: string;
  download: string;
  page_url: string;
  user: string;
}

export interface Clip {
  id: number;
  job_id: string;
  clip_index: number;
  title: string;
  hook: string;
  reason: string;
  virality_score: number;
  start: number;
  end: number;
  duration: number;
  format: string;
  reframe: string;
  clip_path: string;
  srt_path: string;
  thumbnail_path: string;
  liked: number | null;
  metadata: Record<string, unknown> & {
    hook_score?: number;
    flow_score?: number;
    value_score?: number;
    trend_score?: number;
    overall_score?: number;
    caption?: string;
    hashtags?: string[];
    cta?: string;
    broll_placements?: BrollPlacement[];
  };
}

export interface JobDetail {
  job: Job;
  clips: Clip[];
}

export interface ProgressEvent {
  id: string;
  status: Job["status"];
  progress: number;
  message: string;
  error?: string | null;
  updated_at: string;
}
