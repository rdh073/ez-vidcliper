/**
 * Pipeline stage derivation — turns the SSE event stream into a stage state list
 * for the PipelineSidebar.
 *
 * Backend emits messages shaped `"<stage>: <message>"` from
 * `main.run_pipeline_with_context`. Stage names: source, audio, transcribe,
 * highlights, scenes, render, metadata, done.
 */
import type { ProgressEvent } from "../types";

export type StageStatus = "pending" | "active" | "done" | "failed";

export interface StageItem {
  id: string;
  label: string;
  status: StageStatus;
  message?: string;
}

const STAGES: { id: string; label: string }[] = [
  { id: "source", label: "Source" },
  { id: "audio", label: "Audio" },
  { id: "transcribe", label: "Transcribe" },
  { id: "highlights", label: "Highlights" },
  { id: "scenes", label: "Scenes" },
  { id: "render", label: "Render" },
];

// Stages that, when seen, mean Render is also done
const TERMINAL_AFTER_RENDER = new Set(["metadata", "done"]);

function parseStage(message: string): string | null {
  const idx = message.indexOf(":");
  if (idx <= 0) return null;
  const stage = message.slice(0, idx).trim().toLowerCase();
  return stage || null;
}

export function deriveStages(events: ProgressEvent[]): StageItem[] {
  if (events.length === 0) {
    return STAGES.map((s) => ({ ...s, status: "pending" }));
  }

  const last = events[events.length - 1];
  const failed = last.status === "failed";
  const completed = last.status === "completed";
  const seen = new Set<string>();

  for (const e of events) {
    const stage = parseStage(e.message);
    if (stage) seen.add(stage);
  }

  const lastStage = parseStage(last.message);

  return STAGES.map((s, i) => {
    // "Render" gets credit when metadata or done has been seen
    const seenThis = seen.has(s.id) || (s.id === "render" && [...TERMINAL_AFTER_RENDER].some((x) => seen.has(x)));
    const isCurrent = lastStage === s.id;

    if (failed && isCurrent) {
      return { ...s, status: "failed" as StageStatus, message: last.error ?? last.message };
    }
    if (completed) {
      return { ...s, status: "done" as StageStatus };
    }
    if (isCurrent && last.status === "processing") {
      return { ...s, status: "active" as StageStatus, message: last.message.slice(s.id.length + 1).trim() };
    }
    if (seenThis) {
      // We've passed this stage — it's done unless it's literally the current active one
      const laterSeen = STAGES.slice(i + 1).some((x) => seen.has(x.id) || TERMINAL_AFTER_RENDER.has(x.id));
      if (laterSeen || lastStage !== s.id) {
        return { ...s, status: "done" as StageStatus };
      }
    }
    return { ...s, status: "pending" as StageStatus };
  });
}
