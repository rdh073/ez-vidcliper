import { useState } from "react";
import { api } from "../lib/api";
import { useAppStore } from "../store/useAppStore";
import type { Clip } from "../types";

interface ClipCardProps {
  clip: Clip;
  onUpdated?: (clip: Clip) => void;
}

function scoreColor(score: number): string {
  // ≥80 earns the reserved "vital" coral — the on-air light, sparingly used
  // (per ui-ux-inspire-max research, two-color discipline).
  if (score >= 80) return "text-vc-vital";
  if (score >= 60) return "text-vc-score";
  if (score >= 40) return "text-vc-warn";
  return "text-vc-error";
}

function fmtTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
}

export function ClipCard({ clip, onUpdated }: ClipCardProps) {
  const [busy, setBusy] = useState(false);
  const selectClip = useAppStore((s) => s.selectClip);
  const selectedClipId = useAppStore((s) => s.selectedClipId);
  const score = clip.virality_score;
  const isSelected = selectedClipId === clip.id;
  const meta = clip.metadata ?? {};
  const subScores = [
    ["Hook", meta.hook_score],
    ["Flow", meta.flow_score],
    ["Value", meta.value_score],
    ["Trend", meta.trend_score],
  ] as const;

  async function react(liked: boolean | null) {
    setBusy(true);
    try {
      const updated = await api.reactToClip(clip.id, liked);
      onUpdated?.(updated);
    } finally {
      setBusy(false);
    }
  }

  async function rerender() {
    setBusy(true);
    try {
      await api.rerenderClip(clip.id);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article
      onClick={() => selectClip(clip.id)}
      className={`group cursor-pointer rounded-vc border bg-vc-panel p-4 shadow-vc-flat transition hover:border-vc-borderStrong hover:shadow-vc ${
        isSelected ? "border-vc-accent shadow-vc" : "border-vc-border"
      }`}
    >
      <div className="aspect-[9/16] overflow-hidden rounded-lg bg-vc-soft">
        <video
          src={api.clipFileUrl(clip.id, "mp4")}
          poster={
            clip.thumbnail_path ? api.clipFileUrl(clip.id, "thumb") : undefined
          }
          controls
          preload="metadata"
          className="h-full w-full object-contain"
        />
      </div>

      <div className="mt-3 flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className={`vc-tabular font-mono text-[0.65rem] uppercase tracking-[0.18em] ${scoreColor(score)}`}>
            ⚡ {score}/100 {score >= 80 && "🔥"}
          </p>
          <h3 className="mt-0.5 truncate font-display text-lg italic leading-tight">
            {clip.title}
          </h3>
          {clip.hook && (
            <p className="mt-1 text-xs text-vc-muted">🪝 {clip.hook}</p>
          )}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-2 text-[0.7rem] text-vc-faint">
        <span>⏱ {fmtTime(clip.start)} → {fmtTime(clip.end)}</span>
        <span>{clip.duration.toFixed(1)}s</span>
        <span className="rounded-full border border-vc-accent/30 bg-vc-accent/10 px-2 py-0.5 text-vc-accent">
          {clip.format}
        </span>
      </div>

      {subScores.some(([, v]) => typeof v === "number") && (
        <div className="mt-3 grid grid-cols-4 gap-1.5 text-[0.65rem] text-vc-muted">
          {subScores.map(([label, v]) => (
            <div
              key={label}
              className="rounded-lg border border-vc-border bg-vc-soft px-2 py-1.5 text-center"
            >
              <div className="font-mono text-vc-text">{v ?? "—"}</div>
              <div className="text-[0.6rem] uppercase tracking-wide text-vc-faint">
                {label}
              </div>
            </div>
          ))}
        </div>
      )}

      {meta.caption && (
        <p className="mt-3 border-l-2 border-vc-border pl-3 text-xs text-vc-muted">
          {meta.caption}
        </p>
      )}

      {Array.isArray(meta.hashtags) && meta.hashtags.length > 0 && (
        <p className="mt-2 text-[0.7rem] text-vc-faint">
          {meta.hashtags.map((t) => `#${t}`).join(" ")}
        </p>
      )}

      <div className="mt-4 flex gap-2">
        <button
          disabled={busy}
          onClick={() => react(clip.liked === 1 ? null : true)}
          className={`flex-1 rounded-lg border px-3 py-2 text-xs transition ${
            clip.liked === 1
              ? "border-vc-success/50 bg-vc-success/10 text-vc-success"
              : "border-vc-border bg-vc-soft text-vc-muted hover:border-vc-borderStrong"
          }`}
        >
          ▲ Like
        </button>
        <button
          disabled={busy}
          onClick={() => react(clip.liked === 0 ? null : false)}
          className={`flex-1 rounded-lg border px-3 py-2 text-xs transition ${
            clip.liked === 0
              ? "border-vc-error/50 bg-vc-error/10 text-vc-error"
              : "border-vc-border bg-vc-soft text-vc-muted hover:border-vc-borderStrong"
          }`}
        >
          ▼ Skip
        </button>
        <button
          disabled={busy}
          onClick={rerender}
          className="rounded-lg border border-vc-border bg-vc-soft px-3 py-2 text-xs text-vc-muted transition hover:border-vc-borderStrong"
          title="Re-render this clip"
        >
          ↻
        </button>
        <a
          href={api.clipFileUrl(clip.id, "mp4")}
          download
          className="rounded-lg border border-vc-border bg-vc-soft px-3 py-2 text-xs text-vc-muted transition hover:border-vc-borderStrong"
        >
          MP4
        </a>
        <a
          href={api.clipFileUrl(clip.id, "srt")}
          download
          className="rounded-lg border border-vc-border bg-vc-soft px-3 py-2 text-xs text-vc-muted transition hover:border-vc-borderStrong"
        >
          SRT
        </a>
      </div>
    </article>
  );
}
