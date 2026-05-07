import type { AgentContextAttachment } from "../components/agent/types";
import type { BrandTemplate, BrollAsset, Clip, Job } from "../types";

export function jobContextAttachment(job: Job): AgentContextAttachment {
  return {
    id: `job:${job.id}`,
    kind: "job",
    title: `Job ${job.id.slice(0, 8)} (${job.status})`,
    sourceId: job.id,
    text: jsonForAttachment({
      id: job.id,
      source: job.source,
      status: job.status,
      progress: job.progress,
      message: job.message,
      error: job.error,
      clip_count: job.clip_count,
      settings: job.settings,
      created_at: job.created_at,
      updated_at: job.updated_at,
      completed_at: job.completed_at,
    }),
  };
}

export function clipContextAttachment(clip: Clip): AgentContextAttachment {
  return {
    id: `clip:${clip.id}`,
    kind: "clip",
    title: `Clip ${clip.clip_index} - ${clip.title || `${clip.start}-${clip.end}s`}`,
    sourceId: String(clip.id),
    text: jsonForAttachment({
      id: clip.id,
      job_id: clip.job_id,
      clip_index: clip.clip_index,
      title: clip.title,
      hook: clip.hook,
      reason: clip.reason,
      virality_score: clip.virality_score,
      start: clip.start,
      end: clip.end,
      duration: clip.duration,
      format: clip.format,
      reframe: clip.reframe,
      clip_path: clip.clip_path,
      srt_path: clip.srt_path,
      thumbnail_path: clip.thumbnail_path,
      liked: clip.liked,
      metadata: clip.metadata,
    }),
  };
}

export function brollAssetContextAttachment(asset: BrollAsset): AgentContextAttachment {
  return {
    id: `broll:${asset.id}`,
    kind: "broll",
    title: `B-roll ${asset.name}`,
    sourceId: String(asset.id),
    text: jsonForAttachment({
      id: asset.id,
      name: asset.name,
      source_type: asset.source_type,
      source_path: asset.source_path,
      source_url: asset.source_url,
      duration: asset.duration,
      width: asset.width,
      height: asset.height,
      keywords: asset.keywords,
      created_at: asset.created_at,
    }),
  };
}

export function brandTemplateContextAttachment(template: BrandTemplate): AgentContextAttachment {
  return {
    id: `brand:${template.id}`,
    kind: "brand",
    title: `Brand ${template.name}`,
    sourceId: String(template.id),
    text: jsonForAttachment({
      id: template.id,
      name: template.name,
      caption_font_name: template.caption_font_name,
      caption_font_size_pct: template.caption_font_size_pct,
      caption_primary_color: template.caption_primary_color,
      caption_secondary_color: template.caption_secondary_color,
      caption_outline_color: template.caption_outline_color,
      caption_outline_width: template.caption_outline_width,
      caption_margin_v_pct: template.caption_margin_v_pct,
      hook_font_size_pct: template.hook_font_size_pct,
      logo_path: template.logo_path,
      logo_position: template.logo_position,
      logo_scale_pct: template.logo_scale_pct,
      logo_opacity: template.logo_opacity,
      cta_text: template.cta_text,
      cta_duration_s: template.cta_duration_s,
      intro_path: template.intro_path,
      outro_path: template.outro_path,
    }),
  };
}

function jsonForAttachment(value: unknown): string {
  const text = JSON.stringify(value, null, 2);
  return text.length > 7600
    ? `${text.slice(0, 7600)}\n...truncated for chat attachment`
    : text;
}
