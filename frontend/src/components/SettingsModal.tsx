import { useEffect, useState } from "react";

import { api, type SettingsEntry, type SettingsResponse } from "../lib/api";
import { JobFormSheet } from "./JobFormSheet";

interface Props {
  open: boolean;
  onClose: () => void;
}

const SECTION_LABELS: Record<string, { label: string; hint: string }> = {
  providers:     { label: "Providers",   hint: "LLM API keys + default provider/model" },
  transcription: { label: "Transcription", hint: "Whisper + Faster Whisper tuning" },
  external:      { label: "External",    hint: "B-roll, Ollama host, vendor base URLs" },
  advanced:      { label: "Advanced",    hint: "Storage paths — restart required to change" },
};

const SECTION_ORDER = ["providers", "transcription", "external", "advanced"];

/**
 * Settings modal — read the resolved env state, patch hot-reloadable keys.
 *
 * Reuses JobFormSheet's accessibility shell (role=dialog, aria-modal,
 * focus trap, esc-to-close, body-scroll-lock). Tabbed body: each tab
 * lists the section's keys with a typed input + redacted preview for
 * secrets. Per-tab "Save" PATCHes only the dirty fields; the route
 * busts in-process caches so the change takes effect immediately.
 *
 * Dirty-field tracking: edits compare against the value most recently
 * fetched from the backend (or unset if it was unset). A field is dirty
 * when its current input differs from that baseline. Save sends only
 * dirty fields, including null for "user cleared this".
 */
export function SettingsModal({ open, onClose }: Props) {
  const [data, setData] = useState<SettingsResponse | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [activeTab, setActiveTab] = useState<string>(SECTION_ORDER[0]);
  const [saving, setSaving] = useState(false);
  const [savedFlash, setSavedFlash] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Fetch on open. Reset stale state every fresh open so a previous
  // session's drafts / errors don't persist.
  useEffect(() => {
    if (!open) return;
    setError(null);
    setSavedFlash(null);
    setDrafts({});
    api.getSettings().then(setData).catch((e) => setError(String(e)));
  }, [open]);

  function fieldValue(entry: SettingsEntry): string {
    // Drafts win if present (the user has typed). Otherwise the
    // server's plaintext value for non-secrets, empty string for unset
    // or secret entries (we never receive plaintext secrets).
    if (entry.key in drafts) return drafts[entry.key];
    if (entry.secret) return ""; // never echo secrets back
    return entry.value ?? "";
  }

  function updateField(key: string, val: string) {
    setDrafts((d) => ({ ...d, [key]: val }));
  }

  async function handleSave(section: string) {
    if (!data) return;
    const sectionEntries = data.sections[section] ?? [];
    const patch: Record<string, string | null> = {};

    for (const entry of sectionEntries) {
      if (!entry.editable) continue;
      if (!(entry.key in drafts)) continue;
      const draftVal = drafts[entry.key].trim();
      if (entry.secret) {
        // Empty draft on a secret = explicit clear. Non-empty = new value
        // (we sent "" originally, so any non-empty draft is dirty).
        patch[entry.key] = draftVal === "" ? null : draftVal;
      } else {
        const baseline = entry.value ?? "";
        if (draftVal === baseline) continue; // no actual change
        patch[entry.key] = draftVal === "" ? null : draftVal;
      }
    }

    if (Object.keys(patch).length === 0) {
      setSavedFlash("Nothing to save in this section.");
      window.setTimeout(() => setSavedFlash(null), 2000);
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const next = await api.patchSettings(patch);
      setData(next);
      // Drop drafts that were applied — the server is now the source
      // of truth for those keys.
      setDrafts((d) => {
        const out = { ...d };
        for (const k of next.applied) delete out[k];
        return out;
      });
      setSavedFlash(`Saved ${next.applied.length} key${next.applied.length === 1 ? "" : "s"}.`);
      window.setTimeout(() => setSavedFlash(null), 2500);
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <JobFormSheet open={open} onClose={onClose} title="Settings">
      {/* Two-column layout: vertical tab list on the left, section content
          on the right. Sidebar is sticky-top inside the scrolling body so
          long sections still let the user jump tabs without scrolling
          back up. */}
      <div className="flex gap-4 sm:gap-5">
        <nav
          aria-label="Settings sections"
          className="sticky top-0 w-40 shrink-0 self-start border-r border-vc-divider pr-2 sm:w-44"
        >
          <ul className="flex flex-col gap-0.5">
            {SECTION_ORDER.map((id) => {
              const meta = SECTION_LABELS[id];
              const isActive = activeTab === id;
              return (
                <li key={id}>
                  <button
                    type="button"
                    onClick={() => setActiveTab(id)}
                    aria-current={isActive ? "page" : undefined}
                    className={`flex w-full items-center gap-2 rounded-sm border-l-2 px-2 py-1.5 text-left text-[12.5px] transition ${
                      isActive
                        ? "border-vc-accent bg-vc-accent/10 text-vc-accent"
                        : "border-transparent text-vc-muted hover:bg-vc-soft hover:text-vc-text"
                    }`}
                  >
                    {meta.label}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="min-w-0 flex-1">
          {error && (
            <div role="alert" className="mb-3 rounded-md border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-[13px] text-vc-error">
              {error}
            </div>
          )}

          {!data && <div className="text-[13px] text-vc-muted">Loading…</div>}

          {data && SECTION_ORDER.map((sectionId) => {
            if (sectionId !== activeTab) return null;
            const meta = SECTION_LABELS[sectionId];
            const entries = data.sections[sectionId] ?? [];
            const isAdvanced = sectionId === "advanced";
            return (
              <div key={sectionId} className="space-y-3">
                <header className="space-y-0.5">
                  <h3 className="font-display text-subhead font-semibold text-vc-text">
                    {meta.label}
                  </h3>
                  <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-vc-muted">
                    {meta.hint}
                  </p>
                </header>

                {entries.map((entry) => (
                  <SettingRow
                    key={entry.key}
                    entry={entry}
                    value={fieldValue(entry)}
                    onChange={(v) => updateField(entry.key, v)}
                  />
                ))}

                {/* Footer: save / status (right column only — bottom: -1rem
                    pulls into the JobFormSheet body's bottom padding so the
                    bar hugs the modal floor). */}
                {!isAdvanced && (
                  <div className="sticky -bottom-4 mt-4 flex items-center justify-between border-t border-vc-divider bg-vc-raised py-2.5">
                    <span className="font-mono text-[11px] text-vc-muted" aria-live="polite">
                      {savedFlash ?? " "}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleSave(sectionId)}
                      disabled={saving}
                      className="inline-flex h-8 items-center gap-1 rounded-md bg-vc-accent px-3 text-[12px] font-semibold text-vc-accentFg transition hover:bg-vc-accentHover disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {saving ? "Saving…" : "Save changes"}
                    </button>
                  </div>
                )}
                {isAdvanced && (
                  <p className="rounded-md border border-vc-warn/30 bg-vc-warn/10 px-3 py-2 text-[12px] text-vc-warn">
                    These keys are read-only here — changing them requires a backend restart.
                    Edit <code className="font-mono">.env</code> and restart <code className="font-mono">uvicorn</code>.
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </JobFormSheet>
  );
}

function SettingRow({
  entry, value, onChange,
}: {
  entry: SettingsEntry;
  value: string;
  onChange: (v: string) => void;
}) {
  const placeholder = entry.secret && entry.set
    ? `Currently set (${entry.preview}). Type a new value to replace.`
    : entry.set
      ? "Set"
      : "Not set";
  return (
    <label className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[12px] text-vc-text">{entry.key}</span>
        {entry.set && (
          <span className="font-mono text-[10.5px] uppercase tracking-[0.04em] text-vc-success">
            set
          </span>
        )}
        {!entry.set && (
          <span className="font-mono text-[10.5px] uppercase tracking-[0.04em] text-vc-muted">
            unset
          </span>
        )}
      </div>
      <input
        type={entry.secret ? "password" : "text"}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={!entry.editable}
        placeholder={placeholder}
        autoComplete={entry.secret ? "new-password" : "off"}
        spellCheck={false}
        className="rounded-sm border border-vc-border bg-vc-sunken px-2 py-1.5 font-mono text-[12.5px] text-vc-text placeholder:text-vc-muted focus:border-vc-accent focus:outline-hidden disabled:cursor-not-allowed disabled:opacity-50"
      />
    </label>
  );
}
