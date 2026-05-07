import { useEffect, useRef, useState } from "react";

import {
  api,
  type SettingsEntry,
  type SettingsHealthSlice,
  type SettingsOption,
  type SettingsResponse,
} from "../lib/api";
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
 * Responsive preferences dialog with a left navigation rail and one
 * active content panel. Each Save PATCHes only the dirty fields; the
 * route busts in-process caches so the change takes effect immediately.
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
  const modalRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    triggerRef.current = (document.activeElement as HTMLElement | null) ?? null;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    }

    window.addEventListener("keydown", handleKey);
    const frame = window.requestAnimationFrame(() => {
      modalRef.current
        ?.querySelector<HTMLElement>(
          "[data-autofocus], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), button:not([disabled])",
        )
        ?.focus();
    });

    return () => {
      window.removeEventListener("keydown", handleKey);
      document.body.style.overflow = prevOverflow;
      window.cancelAnimationFrame(frame);
      triggerRef.current?.focus?.();
    };
  }, [open, onClose]);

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

  const activeMeta = SECTION_LABELS[activeTab];
  const activeEntries = data?.sections[activeTab] ?? [];
  const activeIsAdvanced = activeTab === "advanced";
  const activeHealthSlice = data
    ? activeTab === "providers"
      ? data.health.llm_provider
      : activeTab === "transcription"
        ? data.health.transcriber
        : null
    : null;
  const activeDirtyCount = Object.keys(buildPatchForSection(activeTab)).length;
  const canSave = activeDirtyCount > 0 && !saving && !activeIsAdvanced;

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-modal-title"
      className="fixed inset-0 z-50 flex items-stretch justify-center bg-vc-bg/82 backdrop-blur-xs motion-safe:animate-[fadeIn_120ms_ease-out] sm:items-center sm:p-4"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={modalRef}
        onMouseDown={(e) => e.stopPropagation()}
        className="flex h-full w-full flex-col overflow-hidden border border-vc-borderStrong bg-vc-raised shadow-vc sm:h-[min(820px,calc(100vh-2rem))] sm:w-[min(1040px,calc(100vw-2rem))] sm:rounded-lg"
      >
        <header className="flex shrink-0 items-center justify-between gap-3 border-b border-vc-divider bg-vc-soft/70 px-4 py-3">
          <div className="min-w-0">
            <h2
              id="settings-modal-title"
              className="font-display text-subhead font-semibold text-vc-text"
            >
              Settings
            </h2>
            <p className="truncate font-mono text-[11px] uppercase tracking-[0.08em] text-vc-muted">
              {activeMeta.hint}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-sm border border-vc-border bg-vc-panel text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
          >
            <span aria-hidden="true">×</span>
          </button>
        </header>

        <div className="flex min-h-0 flex-1 flex-col overflow-hidden md:grid md:grid-cols-[220px_minmax(0,1fr)]">
          <nav
            aria-label="Settings sections"
            className="shrink-0 border-b border-vc-divider bg-vc-panel/70 md:min-h-0 md:border-b-0 md:border-r"
          >
            <ul className="flex gap-1 overflow-x-auto p-2 [scrollbar-width:none] md:h-full md:flex-col md:gap-1 md:overflow-y-auto md:p-3 [&::-webkit-scrollbar]:hidden">
              {SECTION_ORDER.map((id) => {
                const meta = SECTION_LABELS[id];
                const isActive = activeTab === id;
                const dirtyCount = Object.keys(buildPatchForSection(id)).length;
                return (
                  <li key={id} className="shrink-0 md:shrink">
                    <button
                      type="button"
                      onClick={() => setActiveTab(id)}
                      aria-current={isActive ? "page" : undefined}
                      className={`flex h-10 w-full min-w-[8.5rem] items-center justify-between gap-3 rounded-sm border px-3 text-left transition md:h-auto md:min-w-0 md:items-start md:py-2.5 ${
                        isActive
                          ? "border-vc-accent/50 bg-vc-accentSoft text-vc-accent"
                          : "border-transparent text-vc-muted hover:border-vc-border hover:bg-vc-soft hover:text-vc-text"
                      }`}
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-[13px] font-medium">
                          {meta.label}
                        </span>
                        <span className="hidden truncate font-mono text-[10.5px] text-vc-faint md:block">
                          {meta.hint}
                        </span>
                      </span>
                      {dirtyCount > 0 && (
                        <span className="shrink-0 rounded-sm bg-vc-warn/15 px-1.5 py-0.5 font-mono text-[10px] text-vc-warn">
                          {dirtyCount}
                        </span>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          </nav>

          <section className="min-h-0 flex-1 overflow-auto">
            <div className="mx-auto w-full max-w-[760px] space-y-4 p-4 sm:p-5">
              {error && (
                <div role="alert" className="rounded-md border border-vc-error/40 bg-vc-error/10 px-3 py-2 text-[13px] text-vc-error">
                  {error}
                </div>
              )}

              {!data && <div className="text-[13px] text-vc-muted">Loading…</div>}

              {data && (
                <>
                  <header className="space-y-2 border-b border-vc-divider pb-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-display text-heading font-semibold text-vc-text">
                        {activeMeta.label}
                      </h3>
                      {activeHealthSlice && <HealthPill slice={activeHealthSlice} />}
                    </div>
                    {activeHealthSlice && !activeHealthSlice.ready && activeHealthSlice.missing.length > 0 && (
                      <p
                        role="status"
                        className="rounded-md border border-vc-warn/40 bg-vc-warn/10 px-3 py-2 text-[12px] text-vc-warn"
                      >
                        <span className="font-mono">{activeHealthSlice.selected}</span> needs:{" "}
                        <span className="font-mono">{activeHealthSlice.missing.join(", ")}</span>.
                      </p>
                    )}
                  </header>

                  <div className="space-y-4">
                    {activeTab === "providers" ? (
                      <ProviderSubgroups
                        entries={activeEntries
                          .filter((e) => isRelevant(e.key))
                          .map(entryWithModelOptions)}
                        fieldValue={fieldValue}
                        onChange={updateField}
                      />
                    ) : (
                      activeEntries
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
                  </div>

                  {activeIsAdvanced && (
                    <p className="rounded-md border border-vc-warn/30 bg-vc-warn/10 px-3 py-2 text-[12px] text-vc-warn">
                      These keys are read-only here — changing them requires a backend restart.
                      Edit <code className="font-mono">.env</code> and restart <code className="font-mono">uvicorn</code>.
                    </p>
                  )}
                </>
              )}
            </div>
          </section>
        </div>

        <footer className="shrink-0 border-t border-vc-divider bg-vc-soft/80 px-4 py-3">
          <div className="grid w-full gap-3 md:grid-cols-[220px_minmax(0,1fr)]">
            <div className="hidden md:block" />
            <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex min-w-0 items-center gap-3 font-mono text-[11px]">
                {activeDirtyCount > 0 ? (
                  <span className="text-vc-warn" aria-live="polite">
                    {activeDirtyCount} unsaved {activeDirtyCount === 1 ? "change" : "changes"}
                  </span>
                ) : (
                  <span className="text-vc-muted" aria-live="polite">
                    {savedFlash ?? (activeIsAdvanced ? "read-only" : "saved")}
                  </span>
                )}
                {activeDirtyCount > 0 && (
                  <button
                    type="button"
                    onClick={() => handleDiscard(activeTab)}
                    disabled={saving}
                    className="rounded-sm px-1.5 py-0.5 text-vc-muted underline-offset-2 transition hover:text-vc-text hover:underline disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Discard
                  </button>
                )}
              </div>
              <button
                type="button"
                onClick={() => handleSave(activeTab)}
                disabled={!canSave}
                className="inline-flex h-9 items-center justify-center rounded-sm bg-vc-accent px-3 text-[12px] font-semibold text-vc-accentFg transition hover:bg-vc-accentHover disabled:cursor-not-allowed disabled:opacity-40"
              >
                {saving ? "Saving…" : "Save changes"}
              </button>
            </div>
          </div>
        </footer>
      </div>
    </div>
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
    <label className="grid gap-3 rounded-md border border-vc-border/70 bg-vc-soft/35 p-3 shadow-vc-flat md:grid-cols-[minmax(0,1fr)_minmax(240px,320px)] md:items-start">
      <div className="min-w-0 space-y-1">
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
        {entry.description && (
          <span className="block text-[11.5px] leading-snug text-vc-muted">
            {entry.description}
          </span>
        )}
      </div>

      <div className="min-w-0">
        {isSelect ? (
          <select
            value={value}
            onChange={(e) => onChange(e.target.value)}
            disabled={!entry.editable}
            className="h-9 w-full rounded-sm border border-vc-border bg-vc-sunken px-2 font-mono text-[12.5px] text-vc-text focus:border-vc-accent focus:outline-hidden disabled:cursor-not-allowed disabled:opacity-50"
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
            className="h-9 w-full rounded-sm border border-vc-border bg-vc-sunken px-2 font-mono text-[12.5px] text-vc-text placeholder:text-vc-muted focus:border-vc-accent focus:outline-hidden disabled:cursor-not-allowed disabled:opacity-50"
          />
        )}
      </div>
    </label>
  );
}
