/**
 * B-roll asset library + Pexels search.
 *
 * Manages the global pool of B-roll assets:
 *   - upload a local file (multipart POST /broll/upload)
 *   - register a URL (POST /broll)
 *   - search Pexels (POST /broll/search/pexels) and save a hit as an asset
 *   - delete
 *
 * Attaching a B-roll asset to a specific clip happens in SelectedClipPanel.
 * this panel is just the library.
 */
import { useEffect, useState } from "react";

import { brollAssetContextAttachment } from "../../lib/agent-context-attachments";
import { api } from "../../lib/api";
import { useAgentStore } from "../../store/useAgentStore";
import { useAppStore } from "../../store/useAppStore";
import type { BrollAsset, PexelsResult } from "../../types";

export function BrollPanel() {
  const setError = useAppStore((s) => s.setError);
  const addDraftContextAttachment = useAgentStore((s) => s.addDraftContextAttachment);
  const [assets, setAssets] = useState<BrollAsset[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);

  // Pexels search state
  const [pexelsQuery, setPexelsQuery] = useState("");
  const [pexelsHits, setPexelsHits] = useState<PexelsResult[]>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.listBroll()
      .then((r) => { if (!cancelled) setAssets(r.assets); })
      .catch((e) => setError(String(e)))
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [setError]);

  async function refresh() {
    try {
      const r = await api.listBroll();
      setAssets(r.assets);
    } catch (e) {
      setError(String(e));
    }
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      await api.uploadBroll(file.name, file);
      await refresh();
    } catch (err) {
      setError(String(err));
    } finally {
      setUploading(false);
      e.target.value = ""; // allow re-upload of the same file
    }
  }

  async function handleDelete(id: number) {
    if (!confirm("Delete this asset?")) return;
    try {
      await api.deleteBroll(id);
      setAssets((prev) => prev.filter((a) => a.id !== id));
    } catch (e) {
      setError(String(e));
    }
  }

  async function runPexels() {
    if (!pexelsQuery.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const r = await api.searchPexels(pexelsQuery.trim(), { per_page: 8, orientation: "portrait" });
      setPexelsHits(r.results);
    } catch (e) {
      setError(String(e));
      setPexelsHits([]);
    } finally {
      setSearching(false);
    }
  }

  async function savePexelsHit(hit: PexelsResult) {
    try {
      await api.registerBroll({
        name: `Pexels #${hit.id} (${hit.user})`,
        source_type: "pexels",
        source_url: hit.download,
        duration: hit.duration,
        width: hit.width,
        height: hit.height,
        keywords: pexelsQuery,
      });
      await refresh();
    } catch (e) {
      setError(String(e));
    }
  }

  if (loading) return <p className="text-xs text-vc-muted">Loading B-roll...</p>;

  return (
    <div className="space-y-4">
      {/* Upload local file */}
      <label className="flex cursor-pointer flex-col items-center gap-1 rounded-md border border-dashed border-vc-borderStrong px-3 py-4 text-center text-xs text-vc-muted transition hover:border-vc-accent hover:text-vc-accent">
        <span>{uploading ? "Uploading..." : "Upload B-roll file"}</span>
        <span className="font-mono text-[0.62rem] text-vc-faint">
          mp4 / mov / webm
        </span>
        <input
          type="file"
          accept="video/*"
          onChange={handleUpload}
          disabled={uploading}
          className="hidden"
        />
      </label>

      {/* Pexels search */}
      <details className="rounded-md border border-vc-border bg-vc-bg p-3 text-xs [&>summary::-webkit-details-marker]:hidden">
        <summary className="cursor-pointer select-none font-mono text-[0.65rem] uppercase text-vc-faint">
          Pexels stock search
        </summary>
        <div className="mt-3 space-y-3">
          <div className="flex gap-2">
            <input
              value={pexelsQuery}
              onChange={(e) => setPexelsQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") runPexels(); }}
              placeholder="e.g. urban skyline, ocean waves, espresso pour"
              className="flex-1 rounded-md border border-vc-border bg-vc-soft px-3 py-2 text-xs focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
            />
            <button
              type="button"
              onClick={runPexels}
              disabled={searching || !pexelsQuery.trim()}
              className="rounded-md bg-vc-accent px-3 py-2 text-[0.7rem] font-semibold text-vc-accentFg transition-colors hover:bg-vc-accentHover disabled:opacity-40"
            >
              {searching ? "Searching..." : "Search"}
            </button>
          </div>

          {pexelsHits.length > 0 && (
            <ul className="grid grid-cols-2 gap-2">
              {pexelsHits.map((h) => (
                <li
                  key={h.id}
                  className="overflow-hidden rounded-md border border-vc-border bg-vc-soft"
                >
                  <img
                    src={h.thumbnail}
                    alt={`Pexels ${h.id}`}
                    className="h-24 w-full object-cover"
                  />
                  <div className="flex items-center justify-between gap-1 p-2">
                    <p className="truncate font-mono text-[0.62rem] text-vc-faint">
                      {Math.round(h.duration)}s, {h.width}x{h.height}
                    </p>
                    <button
                      type="button"
                      onClick={() => savePexelsHit(h)}
                      className="rounded-md bg-vc-accent/15 px-2 py-0.5 text-[0.65rem] text-vc-accent transition-colors hover:bg-vc-accent/25"
                    >
                      Save
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </details>

      {/* Asset library */}
      {assets.length === 0 ? (
        <p className="text-[0.78rem] text-vc-faint">
          No assets yet. Upload a file or save Pexels results above.
        </p>
      ) : (
        <ul className="space-y-1.5">
          {assets.map((a) => (
            <li
              key={a.id}
              className="flex items-center justify-between gap-2 rounded-md border border-vc-border bg-vc-soft p-3"
            >
              <div className="min-w-0">
                <p className="truncate text-sm text-vc-text">{a.name}</p>
                <p className="truncate font-mono text-[0.62rem] text-vc-faint">
                  {a.source_type}, {Math.round(a.duration || 0)}s
                  {a.width > 0 && a.height > 0 ? `, ${a.width}x${a.height}` : ""}
                </p>
              </div>
              <div className="flex shrink-0 gap-1">
                <button
                  type="button"
                  onClick={() => addDraftContextAttachment(brollAssetContextAttachment(a))}
                  className="rounded-sm border border-vc-border bg-vc-bg px-2 py-1 font-mono text-[0.62rem] uppercase text-vc-muted transition hover:border-vc-accent hover:text-vc-accent"
                >
                  Send
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(a.id)}
                  className="rounded-md border border-vc-border bg-vc-bg px-2 py-1 text-[0.7rem] text-vc-muted transition hover:border-vc-error/40 hover:text-vc-error"
                >
                  Delete
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
