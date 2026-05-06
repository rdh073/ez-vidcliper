import { useRef, useState } from "react";

import { api } from "../lib/api";
import type { AspectRatio, CreateJobRequest, ReframeMode, Tracker } from "../types";

interface JobFormProps {
  onSubmit: (req: CreateJobRequest) => void;
  disabled?: boolean;
}

const REFRAME_LABELS: Record<ReframeMode, string> = {
  face: "Face-tracked",
  blur: "Blur background",
  center: "Center crop",
  split: "Split (top context + bottom face)",
  multi: "Multi-speaker (stacked)",
  none: "Source (no reframe)",
};

const ASPECT_LABELS: Record<AspectRatio, string> = {
  "9:16": "9:16 vertical (TikTok / Reels / Shorts)",
  "1:1": "1:1 square (Feed)",
  "16:9": "16:9 horizontal (YouTube)",
};

const TRACKER_LABELS: Record<Tracker, string> = {
  auto: "Auto (MediaPipe to Haar)",
  mediapipe: "MediaPipe BlazeFace",
  haar: "OpenCV Haar (fallback)",
  scrfd: "InsightFace SCRFD",
};

export function JobForm({ onSubmit, disabled }: JobFormProps) {
  const [source, setSource] = useState("");
  const [numClips, setNumClips] = useState(5);
  const [minDur, setMinDur] = useState(30);
  const [maxDur, setMaxDur] = useState(90);
  const [reframe, setReframe] = useState<ReframeMode>("face");
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>("9:16");
  const [tracker, setTracker] = useState<Tracker>("auto");
  const [karaoke, setKaraoke] = useState(true);
  const [hookOverlay, setHookOverlay] = useState(true);
  const [userPrompt, setUserPrompt] = useState("");

  // File-upload state for the Browse button.
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [uploadingPct, setUploadingPct] = useState<number | null>(null);
  const [uploadedInfo, setUploadedInfo] = useState<{ name: string; size: number } | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  async function handleFilePicked(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadError(null);
    setUploadingPct(0);
    try {
      const res = await api.uploadSource(file, (loaded, total) => {
        setUploadingPct(Math.round((loaded / total) * 100));
      });
      setSource(res.path);
      setUploadedInfo({ name: res.filename, size: res.size });
    } catch (err) {
      setUploadError(String(err));
    } finally {
      setUploadingPct(null);
      // Reset so picking the same file twice still fires onChange
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  function fmtSize(bytes: number): string {
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    if (bytes < 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
    return `${(bytes / 1024 / 1024 / 1024).toFixed(2)} GB`;
  }

  const valid =
    source.trim().length > 0 && minDur < maxDur && numClips >= 1 && numClips <= 20;

  function submit() {
    if (!valid) return;
    onSubmit({
      source: source.trim(),
      num_clips: numClips,
      min_dur: minDur,
      max_dur: maxDur,
      reframe,
      aspect_ratio: aspectRatio,
      tracker,
      karaoke,
      hook_overlay: hookOverlay,
      user_prompt: userPrompt.trim() || null,
    });
  }

  return (
    <section className="rounded-vc border border-vc-border bg-vc-panel p-4 shadow-vc-flat">
      <div className="mb-3 flex items-end justify-between gap-3">
        <div>
          <p className="text-[0.68rem] font-semibold uppercase text-vc-faint">
            Source
          </p>
          <p className="mt-1 text-xs text-vc-muted">Queue a video from a URL, path, or local file.</p>
        </div>
      </div>

      <div className="flex gap-2">
        <input
          id="job-source"
          name="source"
          aria-label="Source URL or local video path"
          value={source}
          onChange={(e) => {
            setSource(e.target.value);
            // Manual edit clears any previous upload context.
            if (uploadedInfo) setUploadedInfo(null);
          }}
          placeholder="https://youtube.com/watch?v=... or /path/to/video.mp4"
          className="flex-1 rounded-md border border-vc-border bg-vc-soft px-4 py-3 text-sm outline-none transition focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
        />
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploadingPct !== null}
          aria-label="Browse for a local video file"
          title="Browse local files (MP4 / MOV / WebM / MKV)"
          className="shrink-0 rounded-md border border-vc-border bg-vc-soft px-4 py-3 text-sm text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text disabled:opacity-50"
        >
          {uploadingPct !== null ? `${uploadingPct}%` : "Browse"}
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="video/mp4,video/quicktime,video/webm,video/x-matroska,.mp4,.mov,.webm,.mkv,.m4v,.avi"
          onChange={handleFilePicked}
          className="hidden"
        />
      </div>

      {uploadedInfo && (
        <p className="mt-2 truncate text-xs text-vc-faint">
          <span className="text-vc-success">Uploaded</span>{" "}
          <span className="font-mono">{uploadedInfo.name}</span>{" "}
          <span className="font-mono">({fmtSize(uploadedInfo.size)})</span>
        </p>
      )}
      {uploadError && (
        <p className="mt-2 text-xs text-vc-error">Upload failed: {uploadError}</p>
      )}

      <p className="mb-3 mt-5 text-[0.68rem] font-semibold uppercase text-vc-faint">
        Output settings
      </p>

      <div className="grid gap-3 sm:grid-cols-3">
        <NumberInput name="num_clips"  label="Clips"        value={numClips} min={1} max={20}  onChange={setNumClips} />
        <NumberInput name="min_dur"    label="Min dur (s)"  value={minDur}   min={5} max={300} onChange={setMinDur} />
        <NumberInput name="max_dur"    label="Max dur (s)"  value={maxDur}   min={5} max={600} onChange={setMaxDur} />
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <SelectInput<ReframeMode>
          name="reframe"
          label="Reframe"
          value={reframe}
          options={REFRAME_LABELS}
          onChange={setReframe}
        />
        <SelectInput<AspectRatio>
          name="aspect_ratio"
          label="Aspect ratio"
          value={aspectRatio}
          options={ASPECT_LABELS}
          onChange={setAspectRatio}
          disabled={reframe === "none"}
        />
        <SelectInput<Tracker>
          name="tracker"
          label="Tracker"
          value={tracker}
          options={TRACKER_LABELS}
          onChange={setTracker}
          disabled={reframe !== "face"}
        />
      </div>

      <div className="mt-4 flex flex-wrap gap-3">
        <Toggle label="Karaoke captions" value={karaoke} onChange={setKaraoke} />
        <Toggle label="Hook overlay" value={hookOverlay} onChange={setHookOverlay} />
      </div>

      <p className="mb-2 mt-5 text-[0.68rem] font-semibold uppercase text-vc-faint">
        Prompt (optional)
      </p>
      <textarea
        id="job-user-prompt"
        name="user_prompt"
        aria-label="Optional natural-language guidance for highlight selection"
        value={userPrompt}
        onChange={(e) => setUserPrompt(e.target.value)}
        rows={2}
        placeholder="e.g. Focus on moments where the speaker discusses pricing strategy"
        className="w-full resize-none rounded-md border border-vc-border bg-vc-soft px-4 py-3 text-sm outline-none focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
      />

      {minDur >= maxDur && (
        <p className="mt-3 text-xs text-vc-error">Min duration must be less than max.</p>
      )}

      <button
        type="button"
        onClick={submit}
        disabled={!valid || disabled}
        className="mt-5 w-full rounded-md bg-vc-accent px-4 py-3 text-sm font-semibold text-[#06201d] shadow-vc-flat transition hover:bg-vc-accent/90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        Generate clips
      </button>
    </section>
  );
}

function NumberInput({
  name, label, value, min, max, onChange,
}: {
  name: string;
  label: string; value: number; min: number; max: number; onChange: (v: number) => void;
}) {
  const id = `job-${name}`;
  return (
    <label className="block" htmlFor={id}>
      <span className="mb-1 block text-xs text-vc-muted">{label}</span>
      <input
        id={id}
        name={name}
        type="number"
        min={min}
        max={max}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 text-sm outline-none focus:border-vc-accent"
      />
    </label>
  );
}

function SelectInput<T extends string>({
  name, label, value, options, onChange, disabled,
}: {
  name: string;
  label: string;
  value: T;
  options: Record<T, string>;
  onChange: (v: T) => void;
  disabled?: boolean;
}) {
  const id = `job-${name}`;
  return (
    <label className="block" htmlFor={id}>
      <span className="mb-1 block text-xs text-vc-muted">{label}</span>
      <select
        id={id}
        name={name}
        value={value}
        onChange={(e) => onChange(e.target.value as T)}
        disabled={disabled}
        className="w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 text-sm outline-none focus:border-vc-accent disabled:opacity-50"
      >
        {(Object.keys(options) as T[]).map((k) => (
          <option key={k} value={k}>{options[k]}</option>
        ))}
      </select>
    </label>
  );
}

function Toggle({
  label, value, onChange,
}: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      onClick={() => onChange(!value)}
      className={`flex items-center gap-2 rounded-md border px-3 py-2 text-xs transition ${
        value
          ? "border-vc-accent/50 bg-vc-accent/10 text-vc-text"
          : "border-vc-border bg-vc-soft text-vc-muted"
      }`}
    >
      <span
        className={`h-2 w-2 rounded-full ${
          value ? "bg-vc-success" : "bg-vc-faint"
        }`}
      />
      {label}
    </button>
  );
}
