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
      <section className="rounded-vc border border-dashed border-vc-border bg-vc-panel p-10 text-center text-sm text-vc-muted">
        No clips yet — submit a job to get started.
      </section>
    );
  }

  return (
    <section>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-display text-lg font-semibold">
          {visible.length} {visible.length === 1 ? "clip" : "clips"}
        </h2>
        <div className="flex gap-2 text-xs">
          <Toggle label="All" active={filter === "all"} onClick={() => setFilter("all")} />
          <Toggle label="Liked" active={filter === "liked"} onClick={() => setFilter("liked")} />
          <span className="mx-2 text-vc-faint">|</span>
          <Toggle
            label="By score"
            active={sort === "score"}
            onClick={() => onSortChange("score")}
          />
          <Toggle
            label="By time"
            active={sort === "chrono"}
            onClick={() => onSortChange("chrono")}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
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
      className={`rounded-lg border px-3 py-1.5 transition ${
        active
          ? "border-vc-accent/50 bg-vc-accent/10 text-vc-accent"
          : "border-vc-border bg-vc-soft text-vc-muted hover:border-vc-borderStrong"
      }`}
    >
      {label}
    </button>
  );
}
