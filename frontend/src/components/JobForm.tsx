import { useState } from "react";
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
  auto: "Auto (MediaPipe → Haar)",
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
    <section className="rounded-vc border border-vc-border bg-vc-panel p-5">
      <p className="mb-3 text-[0.65rem] font-semibold uppercase tracking-[0.18em] text-vc-faint">
        Source
      </p>

      <input
        value={source}
        onChange={(e) => setSource(e.target.value)}
        placeholder="https://youtube.com/watch?v=…  or  /path/to/video.mp4"
        className="w-full rounded-xl border border-vc-border bg-vc-soft px-4 py-3 text-sm outline-none transition focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
      />

      <p className="mb-3 mt-6 text-[0.65rem] font-semibold uppercase tracking-[0.18em] text-vc-faint">
        Output settings
      </p>

      <div className="grid gap-3 sm:grid-cols-3">
        <NumberInput label="Clips" value={numClips} min={1} max={20} onChange={setNumClips} />
        <NumberInput label="Min dur (s)" value={minDur} min={5} max={300} onChange={setMinDur} />
        <NumberInput label="Max dur (s)" value={maxDur} min={5} max={600} onChange={setMaxDur} />
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <SelectInput<ReframeMode>
          label="Reframe"
          value={reframe}
          options={REFRAME_LABELS}
          onChange={setReframe}
        />
        <SelectInput<AspectRatio>
          label="Aspect ratio"
          value={aspectRatio}
          options={ASPECT_LABELS}
          onChange={setAspectRatio}
          disabled={reframe === "none"}
        />
        <SelectInput<Tracker>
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

      <p className="mb-2 mt-6 text-[0.65rem] font-semibold uppercase tracking-[0.18em] text-vc-faint">
        Prompt (optional)
      </p>
      <textarea
        value={userPrompt}
        onChange={(e) => setUserPrompt(e.target.value)}
        rows={2}
        placeholder="e.g. Focus on moments where the speaker discusses pricing strategy"
        className="w-full resize-none rounded-xl border border-vc-border bg-vc-soft px-4 py-3 text-sm outline-none focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
      />

      {minDur >= maxDur && (
        <p className="mt-3 text-xs text-vc-error">Min duration must be less than max.</p>
      )}

      <button
        type="button"
        onClick={submit}
        disabled={!valid || disabled}
        className="mt-5 w-full rounded-xl bg-vc-accent px-4 py-3 text-sm font-semibold text-white shadow-vc transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        Generate clips →
      </button>
    </section>
  );
}

function NumberInput({
  label, value, min, max, onChange,
}: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs text-vc-muted">{label}</span>
      <input
        type="number"
        min={min}
        max={max}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full rounded-xl border border-vc-border bg-vc-soft px-3 py-2 text-sm outline-none focus:border-vc-accent"
      />
    </label>
  );
}

function SelectInput<T extends string>({
  label, value, options, onChange, disabled,
}: {
  label: string;
  value: T;
  options: Record<T, string>;
  onChange: (v: T) => void;
  disabled?: boolean;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs text-vc-muted">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as T)}
        disabled={disabled}
        className="w-full rounded-xl border border-vc-border bg-vc-soft px-3 py-2 text-sm outline-none focus:border-vc-accent disabled:opacity-50"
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
      className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs transition ${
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
