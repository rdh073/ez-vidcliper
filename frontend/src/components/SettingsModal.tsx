import { useEffect, useState } from "react";

import {
  api,
  type SettingsEntry,
  type SettingsHealthSlice,
  type SettingsOption,
  type SettingsResponse,
} from "../lib/api";
import { JobFormSheet } from "./JobFormSheet";
import { SearchableCombobox } from "./SearchableCombobox";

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

// Subgroup taxonomy for the Providers section. Frontier = the three model
// houses we treat as first-class (Anthropic / OpenAI / Google). Compatible
// = OpenAI-API-compatible vendors that work but aren't where we expect
// most users to start. Default-keys (CLIPER_*) drop into "Defaults" at
// the bottom of the section so they sit visually separated from the
// secrets they configure.
const PROVIDERS_SUBGROUPS: Array<{ label: string; keys: string[] }> = [
  {
    label: "Frontier",
    keys: ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"],
  },
  {
    label: "Compatible",
    keys: [
      "OPENROUTER_API_KEY", "XAI_API_KEY", "DEEPSEEK_API_KEY",
      "DASHSCOPE_API_KEY", "QWEN_API_KEY", "MOONSHOT_API_KEY",
      "KIMI_API_KEY", "MINIMAX_API_KEY",
    ],
  },
  {
    label: "Defaults",
    keys: [
      "CLIPER_LLM_PROVIDER", "CLIPER_LLM_MODEL",
      "CLIPER_AGENT_RUNTIME",
      "CLIPER_PROMPT_REFINER_PROVIDER", "CLIPER_PROMPT_REFINER_MODEL",
    ],
  },
];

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

  // Resolved value of a dependency key — drafts win, else the persisted
  // entry's value. Used by isRelevant() so the relevance filter reacts
  // to the user changing CLIPER_TRANSCRIBER in the dropdown BEFORE save.
  function effectiveValue(key: string): string {
    if (key in drafts) return drafts[key];
    if (!data) return "";
    for (const sectionKeys of Object.values(data.sections)) {
      const entry = sectionKeys.find((e) => e.key === key);
      if (entry) return entry.value ?? "";
    }
    return "";
  }

  // For model-keys (CLIPER_LLM_MODEL etc.), build the dropdown options
  // from the catalog of the currently-selected provider. The catalog is
  // keyed off whatever the user has drafted in the linked provider key
  // (or the resolved value if untouched), so toggling the provider
  // immediately re-populates the model list before save.
  //
  // Falls through to the entry's static `options` (none for model keys
  // by default, so the field renders as free-text input) when:
  //   - the link map is missing or empty
  //   - the linked provider has no curated model list
  // Custom values: if the current effective value isn't in the catalog,
  // it's injected at the top so the user keeps their choice visible.
  function entryWithModelOptions(entry: SettingsEntry): SettingsEntry {
    if (!data) return entry;
    const providerKey = data.model_key_links?.[entry.key];
    if (!providerKey) return entry;
    const provider = effectiveValue(providerKey);
    if (!provider) return entry;
    const catalog = data.models_by_provider?.[provider] ?? [];
    if (catalog.length === 0) return entry;
    const current = fieldValue(entry).trim();
    const ids = current && !catalog.includes(current)
      ? [current, ...catalog]
      : catalog;
    return { ...entry, options: ids };
  }

  function isRelevant(key: string): boolean {
    if (!data) return true;
    const rules = data.relevance[key];
    if (!rules) return true;
    return Object.entries(rules).every(([depKey, allowed]) =>
      allowed.includes(effectiveValue(depKey)),
    );
  }

  // Single source of truth for "what would Save send if we clicked it now?".
  // Reused by the Save button (PATCH payload), the dirty-count badge, and
  // the Discard link's enable state.
  function buildPatchForSection(section: string): Record<string, string | null> {
    if (!data) return {};
    const sectionEntries = data.sections[section] ?? [];
    const patch: Record<string, string | null> = {};

    for (const entry of sectionEntries) {
      if (!entry.editable) continue;
      if (!isRelevant(entry.key)) continue;  // hidden rows must not save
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
    return patch;
  }

  function handleDiscard(section: string) {
    if (!data) return;
    const sectionEntries = data.sections[section] ?? [];
    const sectionKeys = new Set(sectionEntries.map((e) => e.key));
    setDrafts((d) => {
      const next: Record<string, string> = {};
      for (const k of Object.keys(d)) {
        if (!sectionKeys.has(k)) next[k] = d[k];
      }
      return next;
    });
  }

  async function handleSave(section: string) {
    const patch = buildPatchForSection(section);
    if (Object.keys(patch).length === 0) return;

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
            const healthSlice = sectionId === "providers"
              ? data.health.llm_provider
              : sectionId === "transcription"
                ? data.health.transcriber
                : null;
            return (
              <div key={sectionId} className="space-y-3">
                <header className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-display text-subhead font-semibold text-vc-text">
                      {meta.label}
                    </h3>
                    {healthSlice && <HealthPill slice={healthSlice} />}
                  </div>
                  <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-vc-muted">
                    {meta.hint}
                  </p>
                  {healthSlice && !healthSlice.ready && healthSlice.missing.length > 0 && (
                    <p
                      role="status"
                      className="rounded-md border border-vc-warn/40 bg-vc-warn/10 px-3 py-2 text-[12px] text-vc-warn"
                    >
                      <span className="font-mono">{healthSlice.selected}</span> needs:{" "}
                      <span className="font-mono">{healthSlice.missing.join(", ")}</span>.
                    </p>
                  )}
                </header>

                {sectionId === "providers" ? (
                  <ProviderSubgroups
                    entries={entries
                      .filter((e) => isRelevant(e.key))
                      .map(entryWithModelOptions)}
                    fieldValue={fieldValue}
                    onChange={updateField}
                  />
                ) : (
                  entries
                    .filter((entry) => isRelevant(entry.key))
                    .map(entryWithModelOptions)
                    .map((entry) => (
                      <SettingRow
                        key={entry.key}
                        entry={entry}
                        value={fieldValue(entry)}
                        onChange={(v) => updateField(entry.key, v)}
                      />
                    ))
                )}

                {/* Footer: save / status (right column only — bottom: -1rem
                    pulls into the JobFormSheet body's bottom padding so the
                    bar hugs the modal floor). Dirty-field count + Discard
                    surface only when there's something pending so the bar
                    stays calm on idle state. */}
                {!isAdvanced && (() => {
                  const dirtyCount = Object.keys(buildPatchForSection(sectionId)).length;
                  const canSave = dirtyCount > 0 && !saving;
                  return (
                    <div className="sticky -bottom-4 mt-4 flex items-center justify-between gap-3 border-t border-vc-divider bg-vc-raised py-2.5">
                      <div className="flex min-w-0 items-center gap-3 font-mono text-[11px]">
                        {dirtyCount > 0 ? (
                          <span className="text-vc-warn" aria-live="polite">
                            {dirtyCount} unsaved {dirtyCount === 1 ? "change" : "changes"}
                          </span>
                        ) : (
                          <span className="text-vc-muted" aria-live="polite">
                            {savedFlash ?? " "}
                          </span>
                        )}
                        {dirtyCount > 0 && (
                          <button
                            type="button"
                            onClick={() => handleDiscard(sectionId)}
                            disabled={saving}
                            className="rounded-sm px-1.5 py-0.5 text-vc-muted underline-offset-2 transition hover:text-vc-text hover:underline disabled:cursor-not-allowed disabled:opacity-40"
                          >
                            Discard
                          </button>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => handleSave(sectionId)}
                        disabled={!canSave}
                        className="inline-flex h-8 items-center gap-1 rounded-md bg-vc-accent px-3 text-[12px] font-semibold text-vc-accentFg transition hover:bg-vc-accentHover disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        {saving ? "Saving…" : "Save changes"}
                      </button>
                    </div>
                  );
                })()}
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

/**
 * Renders the Providers section as three labelled subgroups (Frontier /
 * Compatible / Defaults). Any entries the backend sends that aren't in
 * the taxonomy fall through to a final "Other" group so we never silently
 * drop a key the route added.
 */
/**
 * Readiness pill rendered next to a section title — shows the resolved
 * provider/transcriber and whether it can run with the current config.
 *
 *   ✓ groq                  ← ready, default
 *   ✓ openai (explicit)     ← ready, user set CLIPER_TRANSCRIBER
 *   ⚠ openai_whisper        ← not ready, full reason in the warn callout below
 */
function HealthPill({ slice }: { slice: SettingsHealthSlice }) {
  const tone = slice.ready
    ? "border-vc-success/40 bg-vc-success/10 text-vc-success"
    : "border-vc-warn/40 bg-vc-warn/10 text-vc-warn";
  return (
    <span
      role="status"
      aria-label={
        slice.ready
          ? `Ready: ${slice.selected}`
          : `Not ready: ${slice.selected} — needs ${slice.missing.join(", ")}`
      }
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10.5px] uppercase tracking-[0.04em] ${tone}`}
    >
      <span aria-hidden="true">{slice.ready ? "✓" : "⚠"}</span>
      <span>{slice.selected}</span>
      {slice.explicit && <span className="opacity-60">(set)</span>}
    </span>
  );
}

function ProviderSubgroups({
  entries, fieldValue, onChange,
}: {
  entries: SettingsEntry[];
  fieldValue: (e: SettingsEntry) => string;
  onChange: (key: string, val: string) => void;
}) {
  const byKey = new Map(entries.map((e) => [e.key, e]));
  const seen = new Set<string>();
  const groups = PROVIDERS_SUBGROUPS.map((g) => ({
    label: g.label,
    items: g.keys.map((k) => byKey.get(k)).filter((e): e is SettingsEntry => {
      if (e) seen.add(e.key);
      return !!e;
    }),
  })).filter((g) => g.items.length > 0);

  const leftover = entries.filter((e) => !seen.has(e.key));
  if (leftover.length > 0) {
    groups.push({ label: "Other", items: leftover });
  }

  return (
    <>
      {groups.map((group) => (
        <section key={group.label} className="space-y-3">
          <h4 className="font-mono text-[11px] uppercase tracking-[0.04em] text-vc-faint">
            {group.label}
          </h4>
          {group.items.map((entry) => (
            <SettingRow
              key={entry.key}
              entry={entry}
              value={fieldValue(entry)}
              onChange={(v) => onChange(entry.key, v)}
            />
          ))}
        </section>
      ))}
    </>
  );
}

/**
 * Render a closed-set vocabulary as <option> nodes, grouping entries by
 * their `kind` field when present. Plain strings (no kind) render as
 * ungrouped options at the top — used by keys like CLIPER_FW_DEVICE
 * where local-vs-external isn't meaningful. Grouped options expose the
 * trust trade visually: "Local" = audio stays on this machine,
 * "External" = audio leaves the machine.
 */
function renderOptions(options: Array<string | SettingsOption>) {
  const ungrouped: SettingsOption[] = [];
  const local: SettingsOption[] = [];
  const external: SettingsOption[] = [];

  for (const opt of options) {
    const norm: SettingsOption =
      typeof opt === "string" ? { value: opt } : opt;
    if (norm.kind === "local") local.push(norm);
    else if (norm.kind === "external") external.push(norm);
    else ungrouped.push(norm);
  }

  const renderOpt = (o: SettingsOption) => {
    const display = o.label ?? o.value;
    return (
      <option key={o.value} value={o.value}>
        {o.unconfigured ? `${display} — needs setup` : display}
      </option>
    );
  };

  return (
    <>
      {ungrouped.map(renderOpt)}
      {local.length > 0 && (
        <optgroup label="Local — runs on your machine">
          {local.map(renderOpt)}
        </optgroup>
      )}
      {external.length > 0 && (
        <optgroup label="External — sends data to a third party">
          {external.map(renderOpt)}
        </optgroup>
      )}
    </>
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

  // Render mode by precedence (ordered most-rich → simplest):
  //   combobox → custom searchable popup (filter-as-you-type, kind
  //              badges inline, free-text fallback) for any field with
  //              ≥8 options or input="datalist". Helsinki Design System
  //              guidance: combobox at 8+, native select below that.
  //   select   → strict <select> with closed-set vocabulary plus
  //              "(unset)" sentinel option for clearing.
  //   text     → free-text <input>.
  const hasOptions = Array.isArray(entry.options) && entry.options.length > 0;
  const optionCount = entry.options?.length ?? 0;
  const isCombobox = hasOptions && (entry.input === "datalist" || optionCount >= 8);
  const isSelect = hasOptions && !isCombobox;

  return (
    <label className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <div className="min-w-0">
          <span className="block truncate text-[13px] font-medium text-vc-text">
            {entry.label ?? entry.key}
          </span>
          {entry.label && (
            <span className="block truncate font-mono text-[10.5px] text-vc-faint">
              {entry.key}
            </span>
          )}
        </div>
        {entry.set ? (
          <span className="shrink-0 font-mono text-[10.5px] uppercase tracking-[0.04em] text-vc-success">
            set
          </span>
        ) : (
          <span className="shrink-0 font-mono text-[10.5px] uppercase tracking-[0.04em] text-vc-muted">
            unset
          </span>
        )}
      </div>
      {isSelect ? (
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={!entry.editable}
          className="rounded-sm border border-vc-border bg-vc-sunken px-2 py-1.5 font-mono text-[12.5px] text-vc-text focus:border-vc-accent focus:outline-hidden disabled:cursor-not-allowed disabled:opacity-50"
        >
          <option value="">{entry.set ? "(unset — clear value)" : "(unset)"}</option>
          {renderOptions(entry.options!)}
        </select>
      ) : isCombobox ? (
        <SearchableCombobox
          value={value}
          onChange={onChange}
          options={entry.options!}
          disabled={!entry.editable}
          placeholder={placeholder || "type to search…"}
          allowCustom={entry.input === "datalist"}
        />
      ) : (
        <input
          type={entry.secret ? "password" : "text"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={!entry.editable}
          placeholder={placeholder}
          // API keys are pasted tokens, not passwords the user creates.
          // "new-password" is exactly the value Chrome listens for to
          // offer "Suggest Strong Password" — switching to "off" plus
          // the password-manager opt-out attributes (1Password/LastPass)
          // keeps the field free of credential-form noise. data-form-type
          // tells Chrome this isn't a sign-in/sign-up form.
          autoComplete="off"
          spellCheck={false}
          {...(entry.secret
            ? {
                "data-form-type": "other",
                "data-1p-ignore": "true",
                "data-lpignore": "true",
              }
            : {})}
          className="rounded-sm border border-vc-border bg-vc-sunken px-2 py-1.5 font-mono text-[12.5px] text-vc-text placeholder:text-vc-muted focus:border-vc-accent focus:outline-hidden disabled:cursor-not-allowed disabled:opacity-50"
        />
      )}
      {entry.description && (
        <span className="text-[11.5px] leading-snug text-vc-muted">
          {entry.description}
        </span>
      )}
    </label>
  );
}
