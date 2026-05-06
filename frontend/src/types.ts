export type ReframeMode = "face" | "blur" | "center" | "none";
export type Tracker = "auto" | "mediapipe" | "haar";
export type SortMode = "chrono" | "score";

export interface CreateJobRequest {
  source: string;
  num_clips: number;
  min_dur: number;
  max_dur: number;
  reframe: ReframeMode;
  tracker: Tracker;
  karaoke: boolean;
  hook_overlay: boolean;
  user_prompt?: string | null;
}

export interface JobSettings {
  num_clips: number;
  min_dur: number;
  max_dur: number;
  reframe: ReframeMode;
  tracker?: Tracker;
  karaoke: boolean;
  hook_overlay: boolean;
  user_prompt?: string | null;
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
