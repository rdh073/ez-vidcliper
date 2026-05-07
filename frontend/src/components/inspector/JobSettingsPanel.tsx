import { jobContextAttachment } from "../../lib/agent-context-attachments";
import { useAgentStore } from "../../store/useAgentStore";
import { useAppStore, useJobSettings } from "../../store/useAppStore";

/**
 * Read-only summary of the active job's settings: clip count, durations,
 * reframe + tracker, transcriber + LLM provider, karaoke / hook toggles.
 *
 * Editing settings mid-run isn't supported (settings are immutable once a job
 * is queued); the user re-submits with new settings on a new job.
 */
export function JobSettingsPanel() {
  const settings = useJobSettings();
  const activeJob = useAppStore((s) => s.activeJob);
  const addDraftContextAttachment = useAgentStore((s) => s.addDraftContextAttachment);

  if (!activeJob || !settings) {
    return (
      <div className="rounded-md border border-dashed border-vc-border bg-vc-soft/40 p-4 text-[0.78rem] text-vc-muted">
        Submit a job to see its settings here.
      </div>
    );
  }

  const rows: { label: string; value: string }[] = [
    { label: "Clips", value: String(settings.num_clips) },
    { label: "Duration", value: `${settings.min_dur}-${settings.max_dur}s` },
    { label: "Reframe", value: settings.reframe },
    { label: "Tracker", value: settings.tracker ?? "auto" },
    { label: "Transcriber", value: settings.transcriber ?? "groq" },
    { label: "LLM", value: (settings.llm_provider ?? "gemini") +
        (settings.llm_model ? `, ${settings.llm_model}` : "") },
    { label: "Karaoke", value: settings.karaoke ? "on" : "off" },
    { label: "Hook", value: settings.hook_overlay ? "on" : "off" },
  ];

  return (
    <div className="space-y-2">
      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => addDraftContextAttachment(jobContextAttachment(activeJob))}
          className="rounded-sm border border-vc-borderStrong bg-vc-soft px-2 py-1 font-mono text-[0.62rem] uppercase text-vc-muted transition hover:border-vc-accent hover:text-vc-accent"
        >
          Send to chat
        </button>
      </div>

      <div className="rounded-md border border-vc-border bg-vc-soft p-3">
        <p className="font-mono text-[0.62rem] uppercase text-vc-faint">
          Source
        </p>
        <p className="mt-1 truncate text-xs text-vc-text" title={activeJob.source}>
          {activeJob.source}
        </p>
      </div>

      <dl className="grid grid-cols-2 gap-2">
        {rows.map((r) => (
          <div
            key={r.label}
            className="rounded-md border border-vc-border bg-vc-soft px-3 py-2"
          >
            <dt className="font-mono text-[0.6rem] uppercase text-vc-faint">
              {r.label}
            </dt>
            <dd className="mt-0.5 truncate text-xs text-vc-text">{r.value}</dd>
          </div>
        ))}
      </dl>

      {settings.user_prompt && (
        <div className="rounded-md border border-vc-border bg-vc-soft p-3">
          <p className="font-mono text-[0.6rem] uppercase text-vc-faint">
            Prompt
          </p>
          <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-vc-muted">
            {settings.user_prompt}
          </p>
        </div>
      )}
    </div>
  );
}
