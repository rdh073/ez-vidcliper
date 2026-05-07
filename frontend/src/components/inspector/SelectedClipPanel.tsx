/**
 * Selected clip editor: title / hook / start / end edit + rerender.
 *
 * Wires backend's PATCH /clips/{id} (title, hook, reason, start, end,
 * virality_score) and POST /clips/{id}/rerender. Validates start < end
 * client-side mirroring backend's 422 rule.
 */
import { useEffect, useState } from "react";

import { clipContextAttachment } from "../../lib/agent-context-attachments";
import { api } from "../../lib/api";
import { useAgentStore } from "../../store/useAgentStore";
import { useAppStore, useSelectedClip } from "../../store/useAppStore";

export function SelectedClipPanel() {
  const clip = useSelectedClip();
  const upsertClip = useAppStore((s) => s.upsertClip);
  const setError = useAppStore((s) => s.setError);
  const addDraftContextAttachment = useAgentStore((s) => s.addDraftContextAttachment);

  const [title, setTitle] = useState("");
  const [hook, setHook] = useState("");
  const [start, setStart] = useState("0");
  const [end, setEnd] = useState("0");
  const [busy, setBusy] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);

  // Hydrate the form whenever the selected clip changes
  useEffect(() => {
    if (!clip) return;
    setTitle(clip.title);
    setHook(clip.hook);
    setStart(clip.start.toFixed(2));
    setEnd(clip.end.toFixed(2));
    setSavedAt(null);
  }, [clip?.id]);

  if (!clip) {
    return (
      <div className="rounded-md border border-dashed border-vc-border bg-vc-soft/40 p-4 text-[0.78rem] text-vc-muted">
        Click a clip in the gallery to edit its title, hook, and timing, then
        re-render with one click.
      </div>
    );
  }

  const startN = parseFloat(start);
  const endN = parseFloat(end);
  const windowValid =
    Number.isFinite(startN) && Number.isFinite(endN) && endN > startN && startN >= 0;

  const dirty =
    title !== clip.title ||
    hook !== clip.hook ||
    Math.abs(startN - clip.start) > 0.01 ||
    Math.abs(endN - clip.end) > 0.01;

  async function save() {
    if (!clip || !windowValid) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.patchClip(clip.id, {
        title: title.trim() || clip.title,
        hook: hook.trim(),
        start: startN,
        end: endN,
      });
      upsertClip(updated);
      setSavedAt(Date.now());
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function rerender() {
    if (!clip) return;
    setBusy(true);
    setError(null);
    try {
      await api.rerenderClip(clip.id);
      setSavedAt(Date.now());
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="rounded-md border border-vc-border bg-vc-soft p-3">
        <div className="mb-1 flex items-center justify-between">
          <p className="font-mono text-[0.6rem] uppercase text-vc-faint">
            Clip {clip.clip_index}
          </p>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={() => addDraftContextAttachment(clipContextAttachment(clip))}
              className="rounded-sm border border-vc-border bg-vc-bg px-2 py-1 font-mono text-[0.62rem] uppercase text-vc-muted transition hover:border-vc-accent hover:text-vc-accent"
            >
              Send to chat
            </button>
            <span className="font-mono text-[0.65rem] text-vc-score">
              Score {clip.virality_score}
            </span>
          </div>
        </div>
        <p className="font-mono text-[0.65rem] text-vc-muted">
          {fmtTime(clip.start)} to {fmtTime(clip.end)}, {clip.duration.toFixed(1)}s, {clip.format}
        </p>
      </div>

      <Field label="Title">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={200}
          className="block w-full rounded-lg border border-vc-border bg-vc-soft px-3 py-2 text-sm focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
        />
      </Field>

      <Field label="Hook (≤8 words, all caps)">
        <input
          value={hook}
          onChange={(e) => setHook(e.target.value)}
          maxLength={200}
          className="block w-full rounded-lg border border-vc-border bg-vc-soft px-3 py-2 font-mono text-sm uppercase focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
        />
      </Field>

      <div className="grid grid-cols-2 gap-2">
        <Field label="Start (s)">
          <input
            type="number"
            step="0.1"
            min="0"
            value={start}
            onChange={(e) => setStart(e.target.value)}
            className="block w-full rounded-lg border border-vc-border bg-vc-soft px-3 py-2 font-mono text-sm focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
          />
        </Field>
        <Field label="End (s)">
          <input
            type="number"
            step="0.1"
            min="0"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
            className="block w-full rounded-lg border border-vc-border bg-vc-soft px-3 py-2 font-mono text-sm focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
          />
        </Field>
      </div>

      {!windowValid && (
        <p className="text-xs text-vc-error">End must be greater than start.</p>
      )}

      <div className="flex flex-wrap gap-2 pt-1">
        <button
          type="button"
          onClick={save}
          disabled={!dirty || !windowValid || busy}
          className="flex-1 rounded-md bg-vc-accent px-3 py-2 text-xs font-semibold text-vc-accentFg shadow-vc-flat transition-colors hover:bg-vc-accentHover disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? "Saving..." : "Save edits"}
        </button>
        <button
          type="button"
          onClick={rerender}
          disabled={busy}
          className="rounded-md border border-vc-borderStrong bg-vc-soft px-3 py-2 text-xs text-vc-text transition hover:border-vc-accent disabled:cursor-not-allowed disabled:opacity-40"
          title="Queue a re-render with current edits"
        >
          Re-render
        </button>
      </div>

      {savedAt && (
        <p className="text-[0.7rem] text-vc-success">
          Updated {timeSince(savedAt)} ago.
        </p>
      )}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-mono text-[0.6rem] uppercase text-vc-faint">
        {label}
      </span>
      {children}
    </label>
  );
}

function fmtTime(s: number): string {
  const m = Math.floor(s / 60);
  const r = Math.floor(s % 60);
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
}

function timeSince(ts: number): string {
  const sec = Math.floor((Date.now() - ts) / 1000);
  if (sec < 5) return "just now";
  if (sec < 60) return `${sec}s`;
  return `${Math.floor(sec / 60)}m`;
}
