/**
 * Inspector — right column when the agent panel is closed.
 *
 * Three tabs per the design system wireframe:
 *   Job        — read-only summary of the active job's settings
 *   Brand      — caption template manager (create / edit / delete)
 *   Clip       — selected clip editor (title / hook / window / rerender)
 *
 * Default tab follows context: selecting a clip switches to Clip; otherwise
 * we land on Job when one is active, else Brand.
 */
import { useEffect, useState } from "react";

import { useAppStore, useSelectedClip } from "../store/useAppStore";
import { JobSettingsPanel } from "./inspector/JobSettingsPanel";
import { BrandTemplatePanel } from "./inspector/BrandTemplatePanel";
import { BrollPanel } from "./inspector/BrollPanel";
import { SelectedClipPanel } from "./inspector/SelectedClipPanel";

type Tab = "job" | "brand" | "broll" | "clip";

const LABELS: Record<Tab, string> = {
  job: "Job",
  brand: "Brand",
  broll: "B-roll",
  clip: "Clip",
};

export function Inspector() {
  const activeJob = useAppStore((s) => s.activeJob);
  const selectedClip = useSelectedClip();

  const defaultTab: Tab = selectedClip ? "clip" : activeJob ? "job" : "brand";
  const [tab, setTab] = useState<Tab>(defaultTab);

  // When the user clicks a clip in the gallery, jump to the Clip tab
  useEffect(() => {
    if (selectedClip) setTab("clip");
  }, [selectedClip?.id]);

  return (
    <aside
      className="flex h-full flex-col rounded-vc border border-vc-border bg-vc-panel"
      aria-label="Inspector"
    >
      <header className="flex items-center justify-between border-b border-vc-border px-4 py-3">
        <p className="font-mono text-[0.62rem] uppercase tracking-[0.18em] text-vc-faint">
          Inspector
        </p>
        <nav className="flex gap-1" role="tablist">
          {(["job", "brand", "broll", "clip"] as Tab[]).map((t) => (
            <button
              key={t}
              type="button"
              role="tab"
              aria-selected={tab === t}
              onClick={() => setTab(t)}
              className={`rounded-md px-2.5 py-1 text-[0.7rem] transition ${
                tab === t
                  ? "bg-vc-accent/15 text-vc-accent"
                  : "text-vc-muted hover:text-vc-text"
              }`}
            >
              {LABELS[t]}
              {t === "clip" && selectedClip && (
                <span className="ml-1 font-mono text-[0.62rem] text-vc-score">
                  ⚡{selectedClip.virality_score}
                </span>
              )}
            </button>
          ))}
        </nav>
      </header>

      <div className="flex-1 overflow-auto p-4" role="tabpanel">
        {tab === "job" && <JobSettingsPanel />}
        {tab === "brand" && <BrandTemplatePanel />}
        {tab === "broll" && <BrollPanel />}
        {tab === "clip" && <SelectedClipPanel />}
      </div>
    </aside>
  );
}
