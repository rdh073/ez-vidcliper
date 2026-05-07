import { useEffect, useRef, useState } from "react";

import { useAgentProviderCatalog } from "../hooks/useAgentProviderCatalog";
import { api } from "../lib/api";
import type { SettingsOption } from "../lib/api";
import type {
  AspectRatio,
  CreateJobRequest,
  LlmProvider,
  ReframeMode,
  Tracker,
  Transcriber,
} from "../types";
import { SearchableCombobox } from "./SearchableCombobox";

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

const TRANSCRIBER_LABELS: Record<Transcriber | "auto", string> = {
  auto: "Auto",
  groq: "Groq Whisper",
  faster_whisper: "Faster Whisper local",
  fwhisper_remote: "Faster Whisper remote",
  vexa: "Vexa",
  openai_whisper: "OpenAI Whisper",
  openai_gpt4o_mini: "OpenAI GPT-4o mini",
  openai_gpt4o: "OpenAI GPT-4o",
};

const TRANSCRIBER_VALUES = new Set<string>(
  Object.keys(TRANSCRIBER_LABELS).filter((value) => value !== "auto"),
);

const BEAT_MAP = [
  { label: "Hook", range: "0-3s", tone: "bg-vc-accent" },
  { label: "Proof", range: "3-25s", tone: "bg-vc-progress" },
  { label: "Steps", range: "25-50s", tone: "bg-vc-score" },
  { label: "CTA", range: "50-60s", tone: "bg-vc-success" },
];

export function JobForm({ onSubmit, disabled }: JobFormProps) {
  const [source, setSource] = useState("");
  const [numClips, setNumClips] = useState(5);
  const [minDur, setMinDur] = useState(30);
  const [maxDur, setMaxDur] = useState(90);
  const [reframe, setReframe] = useState<ReframeMode>("face");
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>("9:16");
  const [tracker, setTracker] = useState<Tracker>("auto");
  const [transcriber, setTranscriber] = useState<Transcriber | "auto">("auto");
  const [karaoke, setKaraoke] = useState(true);
  const [hookOverlay, setHookOverlay] = useState(true);
  const [userPrompt, setUserPrompt] = useState("");
  const [refiningPrompt, setRefiningPrompt] = useState(false);
  const [promptRefineError, setPromptRefineError] = useState<string | null>(null);
  const {
    providers,
    defaultProvider,
    defaultModel,
    loadError: providerLoadError,
  } = useAgentProviderCatalog();
  const [llmProvider, setLlmProvider] = useState<LlmProvider | "auto">("auto");
  const [llmModel, setLlmModel] = useState("");
  const [llmSelectionTouched, setLlmSelectionTouched] = useState(false);
  const [transcriberOptions, setTranscriberOptions] = useState<Partial<Record<Transcriber | "auto", string>>>({
    auto: TRANSCRIBER_LABELS.auto,
  });
  const [transcriberLoadError, setTranscriberLoadError] = useState(false);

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
  const durationWindow = `${minDur}-${maxDur}s`;
  const canRefinePrompt = userPrompt.trim().length > 0 && !refiningPrompt && !disabled;
  const selectedProvider = providers.find((provider) => provider.id === llmProvider) ?? providers[0];
  const modelOptions = llmProvider === "auto"
    ? []
    : selectedProvider.models.length > 0
      ? selectedProvider.models
      : selectedProvider.default_model
        ? [selectedProvider.default_model]
        : [];
  const previewModel = llmProvider === "auto"
    ? defaultModel
    : llmModel || selectedProvider.default_model;
  const providerOptions = providers.map((provider) => ({
    value: provider.id,
    label: provider.label,
  }));
  const modelDropdownValue = llmProvider === "auto" ? defaultModel || "" : llmModel;
  const modelDropdownOptions = llmProvider === "auto"
    ? [{ value: defaultModel || "", label: defaultModel || "Auto" }]
    : modelOptions.length > 0
      ? modelOptions
      : [{ value: "", label: "Provider default" }];
  const transcriptLabel = transcriberOptions[transcriber]
    ?? TRANSCRIBER_LABELS[transcriber]
    ?? transcriber;

  useEffect(() => {
    let cancelled = false;

    api.getSettings()
      .then((settings) => {
        if (cancelled) return;
        const entry = settings.sections.transcription?.find(
          (item) => item.key === "CLIPER_TRANSCRIBER",
        );
        const resolved = settings.health.transcriber.selected;
        const resolvedLabel = isTranscriber(resolved)
          ? TRANSCRIBER_LABELS[resolved]
          : resolved;
        const next: Partial<Record<Transcriber | "auto", string>> = {
          auto: resolvedLabel ? `Auto: ${resolvedLabel}` : TRANSCRIBER_LABELS.auto,
        };

        for (const option of entry?.options ?? []) {
          const normalized = normalizeSettingsOption(option);
          if (!isTranscriber(normalized.value)) continue;
          const baseLabel = normalized.label ?? TRANSCRIBER_LABELS[normalized.value];
          next[normalized.value] = normalized.unconfigured
            ? `${baseLabel} (needs setup)`
            : baseLabel;
        }

        setTranscriberOptions(next);
        setTranscriberLoadError(false);
      })
      .catch(() => {
        if (cancelled) return;
        setTranscriberOptions({ auto: TRANSCRIBER_LABELS.auto });
        setTranscriberLoadError(true);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (transcriberOptions[transcriber]) return;
    setTranscriber("auto");
  }, [transcriber, transcriberOptions]);

  useEffect(() => {
    if (llmSelectionTouched || defaultProvider === "auto") return;

    const spec = providers.find((provider) => provider.id === defaultProvider);
    if (!spec || spec.id === "auto") return;

    setLlmProvider(spec.id as LlmProvider);
    setLlmModel(defaultModel || spec.default_model || spec.models[0] || "");
  }, [defaultModel, defaultProvider, llmSelectionTouched, providers]);

  function handleProviderChange(provider: string) {
    const next = provider as LlmProvider | "auto";
    const spec = providers.find((item) => item.id === provider);
    setLlmSelectionTouched(true);
    setLlmProvider(next);
    setLlmModel(next === "auto" ? "" : spec?.default_model || spec?.models[0] || "");
  }

  async function refinePrompt() {
    const draft = userPrompt.trim();
    if (!draft || refiningPrompt) return;

    setPromptRefineError(null);
    setRefiningPrompt(true);
    try {
      const refined = await api.refinePrompt({ draft, language: "en" });
      setUserPrompt(refined.refined.trim() || draft);
    } catch (err) {
      setPromptRefineError(String(err));
    } finally {
      setRefiningPrompt(false);
    }
  }

  function submit() {
    if (!valid || refiningPrompt) return;
    onSubmit({
      source: source.trim(),
      num_clips: numClips,
      min_dur: minDur,
      max_dur: maxDur,
      reframe,
      aspect_ratio: aspectRatio,
      tracker,
      transcriber: transcriber === "auto" ? null : transcriber,
      karaoke,
      hook_overlay: hookOverlay,
      user_prompt: userPrompt.trim() || null,
      llm_provider: llmProvider === "auto" ? null : llmProvider,
      llm_model: llmProvider === "auto" ? null : llmModel.trim() || null,
    });
  }

  return (
    <section className="vc-control-panel overflow-clip rounded-vc">
      <div className="grid gap-0 lg:grid-cols-[minmax(0,1fr)_220px]">
        <div className="border-b border-vc-divider p-4 lg:border-b-0 lg:border-r">
          <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
                Launch brief
              </p>
              <h2 className="mt-1 font-display text-heading font-semibold text-vc-text">
                Generate a review{" "}
                <span className="font-serif italic font-normal text-vc-accent">queue</span>
              </h2>
              <p className="mt-1 max-w-2xl text-xs leading-5 text-vc-muted">
                Start from a URL, path, or upload, then constrain the output for vertical review.
              </p>
            </div>
            <span className="rounded-full border border-vc-border bg-vc-soft px-2.5 py-1 font-mono text-[0.62rem] uppercase text-vc-faint">
              {valid ? "ready" : "needs source"}
            </span>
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
              className="min-w-0 flex-1 rounded-md border border-vc-border bg-vc-bg/55 px-4 py-3 text-sm transition-colors placeholder:text-vc-faint focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={uploadingPct !== null}
              aria-label="Browse for a local video file"
              title="Browse local files (MP4 / MOV / WebM / MKV)"
              className="shrink-0 rounded-md border border-vc-border bg-vc-soft px-4 py-3 text-sm text-vc-muted transition-colors hover:border-vc-borderStrong hover:text-vc-text disabled:opacity-50"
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

          <div className="mt-5 grid grid-cols-[repeat(auto-fit,minmax(min(100%,18rem),1fr))] gap-4">
            <div>
              <p className="mb-3 font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
                Output limits
              </p>
              <div className="grid gap-3 sm:grid-cols-3">
                <NumberInput name="num_clips"  label="Clips"        value={numClips} min={1} max={20}  onChange={setNumClips} />
                <NumberInput name="min_dur"    label="Min dur (s)"  value={minDur}   min={5} max={300} onChange={setMinDur} />
                <NumberInput name="max_dur"    label="Max dur (s)"  value={maxDur}   min={5} max={600} onChange={setMaxDur} />
              </div>
            </div>

            <div>
              <p className="mb-3 font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
                Format controls
              </p>
              <div className="grid gap-3">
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
            </div>
          </div>

          <div className="mt-4 flex flex-wrap gap-3">
            <Toggle label="Karaoke captions" value={karaoke} onChange={setKaraoke} />
            <Toggle label="Hook overlay" value={hookOverlay} onChange={setHookOverlay} />
          </div>

          <div className="mb-2 mt-5 flex items-center justify-between gap-3">
            <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
              Agent guidance
            </p>
            <button
              type="button"
              onClick={refinePrompt}
              disabled={!canRefinePrompt}
              aria-label="Improve prompt clarity"
              className="inline-flex items-center gap-1.5 rounded-md border border-vc-accent/70 bg-vc-accent px-3 py-1.5 text-xs font-semibold text-vc-accentFg shadow-[0_0_18px_rgba(91,126,248,0.42),inset_0_1px_0_rgba(255,255,255,0.24)] transition hover:border-vc-accentHover hover:bg-vc-accentHover hover:shadow-[0_0_24px_rgba(122,150,255,0.58),inset_0_1px_0_rgba(255,255,255,0.28)] disabled:cursor-not-allowed disabled:border-vc-border disabled:bg-vc-soft disabled:text-vc-faint disabled:shadow-none"
            >
              <SparkleIcon active={canRefinePrompt} />
              {refiningPrompt ? "Improving..." : "Improve clarity"}
            </button>
          </div>
          <textarea
            id="job-user-prompt"
            name="user_prompt"
            aria-label="Optional natural-language guidance for highlight selection"
            value={userPrompt}
            onChange={(e) => setUserPrompt(e.target.value)}
            rows={3}
            placeholder="Focus on moments where the speaker discusses pricing strategy."
            className="w-full resize-none rounded-md border border-vc-border bg-vc-bg/55 px-4 py-3 text-sm transition-colors placeholder:text-vc-faint focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
          />
          {promptRefineError && (
            <p className="mt-2 text-xs text-vc-error">Prompt refine failed: {promptRefineError}</p>
          )}

          {minDur >= maxDur && (
            <p className="mt-3 text-xs text-vc-error">Min duration must be less than max.</p>
          )}
        </div>

        <aside className="min-w-0 flex flex-col justify-between gap-3 bg-vc-soft/70 p-3.5">
          <div>
            <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">
              Run summary
            </p>
            <dl className="mt-2 space-y-1.5 text-xs">
              <SummaryRow label="Target" value={`${numClips} clips`} />
              <SummaryRow label="Window" value={durationWindow} />
              <SummaryRow label="Frame" value={reframe === "none" ? "source" : aspectRatio} />
              <SummaryRow label="Tracker" value={reframe === "face" ? tracker : "not used"} />
              <SummaryRow label="Transcript" value={transcriptLabel} />
              <SummaryRow label="AI provider" value={llmProvider === "auto" ? "auto" : selectedProvider.label} />
              <SummaryRow label="AI model" value={previewModel || "auto"} />
              <SummaryRow label="Captions" value={karaoke ? "enabled" : "off"} />
              <SummaryRow label="Hook" value={hookOverlay ? "enabled" : "off"} />
            </dl>

            <div className="mt-3">
              <p className="mb-2 font-mono text-[0.6rem] uppercase text-vc-faint">
                Processing engines
              </p>
              <div className="grid gap-2">
                <SelectInput<Transcriber | "auto">
                  name="transcriber"
                  label="Transcript engine"
                  value={transcriber}
                  options={transcriberOptions}
                  onChange={setTranscriber}
                />

                <div className="block">
                  <span className="mb-1 block text-xs text-vc-muted">AI provider</span>
                  <SearchableCombobox
                    value={llmProvider}
                    onChange={handleProviderChange}
                    options={providerOptions}
                    allowCustom={false}
                    allowClear={false}
                    placeholder="Pick provider"
                  />
                </div>

                <div className="block">
                  <span className="mb-1 block text-xs text-vc-muted">AI model</span>
                  <SearchableCombobox
                    value={modelDropdownValue}
                    onChange={setLlmModel}
                    options={modelDropdownOptions}
                    disabled={llmProvider === "auto" || modelOptions.length === 0}
                    allowCustom={false}
                    allowClear={false}
                    placeholder={llmProvider === "auto" ? "Auto" : "Pick model"}
                  />
                </div>
              </div>
              {providerLoadError && (
                <p className="mt-2 text-xs text-vc-warn">Model catalog unavailable</p>
              )}
              {transcriberLoadError && (
                <p className="mt-2 text-xs text-vc-warn">Transcript catalog unavailable</p>
              )}
            </div>

            <div className="mt-3">
              <p className="mb-2 font-mono text-[0.6rem] uppercase text-vc-faint">
                Beat map
              </p>
              <div className="overflow-hidden rounded-md border border-vc-border bg-vc-bg/55">
                <div className="grid grid-cols-[0.8fr_2.2fr_2.5fr_1fr]">
                  {BEAT_MAP.map((beat) => (
                    <div key={beat.label} className={`${beat.tone} h-1.5`} />
                  ))}
                </div>
                <div className="grid grid-cols-4 divide-x divide-vc-divider">
                  {BEAT_MAP.map((beat) => (
                    <div key={beat.label} className="min-w-0 px-2 py-2">
                      <span className="text-xs text-vc-text">{beat.label}</span>
                      <span className="mt-0.5 block truncate font-mono text-[0.58rem] text-vc-faint">{beat.range}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={submit}
            disabled={!valid || disabled || refiningPrompt}
            className="w-full rounded-md bg-vc-accent px-4 py-3 text-sm font-semibold text-vc-accentFg shadow-vc-flat transition-colors hover:bg-vc-accentHover disabled:cursor-not-allowed disabled:opacity-40"
          >
            Generate clips
          </button>
        </aside>
      </div>
    </section>
  );
}

function normalizeSettingsOption(option: string | SettingsOption): SettingsOption {
  return typeof option === "string" ? { value: option } : option;
}

function isTranscriber(value: string): value is Transcriber {
  return TRANSCRIBER_VALUES.has(value);
}

function SparkleIcon({ active }: { active: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      className={`h-3.5 w-3.5 shrink-0 ${active ? "text-vc-vital" : "text-vc-faint"}`}
      fill="none"
    >
      <path
        d="M10 2.8 11.7 7l4.3 1.7-4.3 1.6L10 14.7l-1.7-4.4L4 8.7 8.3 7 10 2.8Z"
        fill="currentColor"
      />
      <path
        d="m15.5 12.8.7 1.6 1.6.6-1.6.7-.7 1.6-.6-1.6-1.6-.7 1.6-.6.6-1.6ZM4.7 3.7l.5 1.2 1.2.5-1.2.5-.5 1.2-.5-1.2L3 5.4l1.2-.5.5-1.2Z"
        fill="currentColor"
        opacity="0.85"
      />
    </svg>
  );
}

function SummaryRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="grid min-w-0 grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] items-center gap-3 border-b border-vc-divider pb-1.5">
      <dt className="min-w-0 truncate text-vc-faint">{label}</dt>
      <dd className="min-w-0 truncate text-left font-mono text-vc-text sm:text-right" title={value}>
        {value}
      </dd>
    </div>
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
        className="w-full rounded-md border border-vc-border bg-vc-bg/55 px-3 py-2 text-sm transition-colors focus:border-vc-accent"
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
  options: Partial<Record<T, string>>;
  onChange: (v: T) => void;
  disabled?: boolean;
}) {
  const comboOptions = (Object.keys(options) as T[]).map((key) => ({
    value: key,
    label: options[key] ?? key,
  }));

  return (
    <div className="block">
      <span className="mb-1 block text-xs text-vc-muted">{label}</span>
      <input type="hidden" name={name} value={value} />
      <SearchableCombobox
        value={value}
        onChange={(next) => onChange(next as T)}
        options={comboOptions}
        disabled={disabled}
        allowCustom={false}
        allowClear={false}
        placeholder={`Pick ${label.toLowerCase()}`}
      />
    </div>
  );
}

function Toggle({
  label, value, onChange,
}: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      onClick={() => onChange(!value)}
      className={`flex items-center gap-2 rounded-md border px-3 py-2 text-xs transition-colors ${
        value
          ? "border-vc-accent/50 bg-vc-accent/10 text-vc-text"
          : "border-vc-border bg-vc-bg/45 text-vc-muted hover:border-vc-borderStrong hover:text-vc-text"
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
