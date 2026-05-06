import { useState } from "react";
import type { Clip, SortMode } from "../types";
import { ClipCard } from "./ClipCard";

interface ClipGalleryProps {
  clips: Clip[];
  sort: SortMode;
  onSortChange: (s: SortMode) => void;
  onClipUpdated: (clip: Clip) => void;
}

export function ClipGallery({ clips, sort, onSortChange, onClipUpdated }: ClipGalleryProps) {
  const [filter, setFilter] = useState<"all" | "liked">("all");
  const visible = filter === "liked" ? clips.filter((c) => c.liked === 1) : clips;

  if (clips.length === 0) {
    return (
      <section className="vc-control-panel rounded-vc border-dashed p-8 text-center text-sm text-vc-muted">
        No clips yet. Submit a job to build the review queue.
      </section>
    );
  }

  return (
    <section className="space-y-3">
      <div className="vc-control-panel flex flex-wrap items-center justify-between gap-3 rounded-vc px-4 py-3">
        <div>
          <p className="font-mono text-[0.65rem] font-semibold uppercase text-vc-faint">Review queue</p>
          <h2 className="mt-1 font-display text-lg font-semibold">
            {visible.length} {visible.length === 1 ? "clip" : "clips"}
          </h2>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <div className="flex rounded-md border border-vc-border bg-vc-bg/60 p-0.5">
            <Toggle label="All" active={filter === "all"} onClick={() => setFilter("all")} />
            <Toggle label="Liked" active={filter === "liked"} onClick={() => setFilter("liked")} />
          </div>
          <div className="flex rounded-md border border-vc-border bg-vc-bg/60 p-0.5">
            <Toggle
              label="Score"
              active={sort === "score"}
              onClick={() => onSortChange("score")}
            />
            <Toggle
              label="Time"
              active={sort === "chrono"}
              onClick={() => onSortChange("chrono")}
            />
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
        {visible.map((c) => (
          <ClipCard key={c.id} clip={c} onUpdated={onClipUpdated} />
        ))}
      </div>
    </section>
  );
}

function Toggle({
  label, active, onClick,
}: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded px-3 py-1.5 transition-colors ${
        active
          ? "bg-vc-accent/15 text-vc-accent"
          : "text-vc-muted hover:bg-vc-soft hover:text-vc-text"
      }`}
    >
      {label}
    </button>
  );
}
