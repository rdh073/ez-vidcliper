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

export type ReframeMode =
  | "face" | "blur" | "center" | "split" | "multi" | "none";
export type AspectRatio = "9:16" | "1:1" | "16:9";
export type Tracker = "auto" | "mediapipe" | "haar" | "scrfd";
export type SortMode = "chrono" | "score";
export type Transcriber =
  | "groq" | "faster_whisper" | "openai_whisper"
  | "openai_gpt4o" | "openai_gpt4o_mini";
export type LlmProvider =
  | "claude_oauth" | "anthropic_api" | "gemini" | "openai" | "openrouter"
  | "ollama" | "deepseek" | "qwen" | "kimi" | "xai" | "minimax";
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

export interface CreateJobRequest {
  source: string;
  num_clips: number;
  min_dur: number;
  max_dur: number;
  reframe: ReframeMode;
  aspect_ratio: AspectRatio;
  tracker: Tracker;
  karaoke: boolean;
  hook_overlay: boolean;
  user_prompt?: string | null;
  template_id?: number | null;
  llm_provider?: LlmProvider | null;
  llm_model?: string | null;
}

export interface PromptRefineRequest {
  draft: string;
  audience?: string | null;
  vibe?: string | null;
  language?: string;
}

export interface PromptRefineResponse {
  refined: string;
  bullets: string[];
  reasoning: string;
}

export interface JobSettings {
  num_clips: number;
  min_dur: number;
  max_dur: number;
  reframe: ReframeMode;
  aspect_ratio?: AspectRatio;
  tracker?: Tracker;
  karaoke: boolean;
  hook_overlay: boolean;
  user_prompt?: string | null;
  template_id?: number | null;
  llm_provider?: LlmProvider | null;
  llm_model?: string | null;
}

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
