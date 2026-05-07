/**
 * AgentProviderSwitch: small dropdown in the Agent pane header chyron
 * that lets the user pick the LLM provider + model + provider-side
 * built-in tools (web_search / web_fetch) for the current session.
 * Changing any of those re-creates the session via the parent's key-based
 * remount in App.tsx.
 *
 * Provider choices come from the backend catalog. "auto" lets the backend
 * pick the configured API-key provider, OAuth fallback, or Gemini fallback.
 */
import { useEffect, useState } from "react";

import { useAgentProviderCatalog } from "../../hooks/useAgentProviderCatalog";
import type { BuiltinToolName } from "../../lib/agent-api";

interface Props {
  provider: string;
  model: string;
  builtinTools: BuiltinToolName[];
  onChange: (provider: string, model: string, builtinTools: BuiltinToolName[]) => void;
}

const BUILTIN_TOOL_LABELS: Record<BuiltinToolName, { label: string; hint: string }> = {
  web_search: { label: "Web search", hint: "Provider-side live web search" },
  web_fetch:  { label: "Web fetch",  hint: "Fetch a URL into the model's context" },
};

export function AgentProviderSwitch({ provider, model, builtinTools, onChange }: Props) {
  const [open, setOpen] = useState(false);
  const [modelQuery, setModelQuery] = useState("");
  const { providers, defaultModel, loadError } = useAgentProviderCatalog();
  const current = providers.find((p) => p.id === provider) ?? providers[0];
  const displayedModel = model || (provider === "auto" ? defaultModel : current.default_model);
  const supportedBuiltins = (current.builtin_tools_supported ?? []) as BuiltinToolName[];

  // Reset the model search whenever the menu closes or the active provider
  // changes — a stale query against a different provider's model list is
  // confusing and would silently hide all options.
  useEffect(() => {
    if (!open) setModelQuery("");
  }, [open]);
  useEffect(() => {
    setModelQuery("");
  }, [provider]);

  function toggleBuiltin(tool: BuiltinToolName) {
    const next = builtinTools.includes(tool)
      ? builtinTools.filter((t) => t !== tool)
      : [...builtinTools, tool];
    onChange(provider, model, next);
  }

  return (
    <div className="relative min-w-0 flex-1">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        title="Switch agent provider / model"
        aria-haspopup="menu"
        aria-expanded={open}
        className="grid h-8 w-full min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-2 rounded-sm border border-vc-border bg-vc-soft px-2 font-mono text-[0.65rem] text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
      >
        <span className="flex min-w-0 items-center gap-1">
          <span className="truncate normal-case text-vc-text">
            {shortProvider(current.label)}
          </span>
          {displayedModel && (
            <span className="min-w-0 truncate text-vc-faint">
              / {shortModel(displayedModel)}
            </span>
          )}
        </span>
        <span aria-hidden="true" className="shrink-0 text-vc-faint">
          ▾
        </span>
      </button>

      {open && (
        <>
          <button
            type="button"
            tabIndex={-1}
            aria-label="Close provider menu"
            className="fixed inset-0 z-30"
            onClick={() => setOpen(false)}
          />
          <div
            role="menu"
            className="absolute left-0 top-full z-40 mt-1 w-[min(20rem,calc(100vw-2rem))] max-h-[60vh] overflow-auto rounded-md border border-vc-borderStrong bg-vc-panel p-1 shadow-vc"
          >
            {loadError && (
              <div className="mb-1 rounded-sm border border-vc-warn/40 bg-vc-warn/10 px-2 py-1.5 text-[0.65rem] text-vc-warn">
                Model catalog unavailable
              </div>
            )}
            {providers.map((p) => (
              <div key={p.id} className="px-1">
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    const nextModel = p.default_model || p.models[0] || "";
                    // Switching providers nukes builtin_tools — the new
                    // provider's support set may not include the prior
                    // selection, and silently dropping invalid options
                    // would confuse the user. They re-tick what they want.
                    onChange(p.id, p.id === "auto" ? "" : nextModel, []);
                    if (p.models.length === 0) setOpen(false);
                  }}
                  className={`flex w-full items-center justify-between rounded px-2 py-1.5 text-left text-xs transition ${
                    p.id === provider
                      ? "bg-vc-accent/15 text-vc-accent"
                      : "text-vc-text hover:bg-vc-raised"
                  }`}
                >
                  <span>{p.label}</span>
                  {p.id === "auto" && (
                    <span className="font-mono text-[0.6rem] text-vc-faint">backend</span>
                  )}
                </button>
                {p.id === provider && p.models.length > 0 && (() => {
                  const q = modelQuery.trim().toLowerCase();
                  const matches = q ? p.models.filter((m) => m.toLowerCase().includes(q)) : p.models;
                  return (
                    <div className="mb-1 ml-2 mt-0.5 border-l border-vc-divider pl-2">
                      {/* Search visible only when the list is long enough to
                          benefit from filtering — Gemini's 17 models are the
                          motivating case. Single-digit lists fit on screen
                          and don't need the chrome. */}
                      {p.models.length >= 4 && (
                        <input
                          type="search"
                          value={modelQuery}
                          onChange={(e) => setModelQuery(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Escape") {
                              e.stopPropagation();
                              setModelQuery("");
                            } else if (e.key === "Enter" && matches[0]) {
                              e.preventDefault();
                              onChange(p.id, matches[0], builtinTools);
                              setOpen(false);
                            }
                          }}
                          placeholder="Filter models…"
                          aria-label={`Filter ${p.label} models`}
                          className="mb-1 block w-full rounded-sm border border-vc-border bg-vc-sunken px-2 py-1 font-mono text-[0.7rem] text-vc-text placeholder:text-vc-muted focus:border-vc-accent focus:outline-hidden"
                        />
                      )}
                      <ul>
                        {matches.map((m) => (
                          <li key={m}>
                            <button
                              type="button"
                              role="menuitem"
                              onClick={() => {
                                onChange(p.id, m, builtinTools);
                                setOpen(false);
                              }}
                              className={`block w-full rounded px-2 py-1 text-left font-mono text-[0.7rem] transition ${
                                m === model
                                  ? "bg-vc-accent/10 text-vc-accent"
                                  : "text-vc-muted hover:bg-vc-raised hover:text-vc-text"
                              }`}
                            >
                              {m}
                            </button>
                          </li>
                        ))}
                      </ul>
                      {matches.length === 0 && (
                        <p className="px-2 py-1 font-mono text-[0.65rem] text-vc-muted">
                          No models match {`"${modelQuery}"`}.
                        </p>
                      )}
                    </div>
                  );
                })()}
              </div>
            ))}

            {/* Built-in tools section — provider-side capabilities the user
                can opt into per session. Disabled rows show why. */}
            <div className="mt-2 border-t border-vc-divider pt-2">
              <p className="px-2 pb-1 font-mono text-[0.6rem] uppercase tracking-[0.18em] text-vc-faint">
                Provider tools
              </p>
              {(Object.keys(BUILTIN_TOOL_LABELS) as BuiltinToolName[]).map((tool) => {
                const supported = supportedBuiltins.includes(tool);
                const checked = builtinTools.includes(tool);
                const meta = BUILTIN_TOOL_LABELS[tool];
                return (
                  <label
                    key={tool}
                    title={
                      supported
                        ? meta.hint
                        : `${current.label} doesn't support ${meta.label.toLowerCase()}.`
                    }
                    className={`flex w-full items-center justify-between gap-3 rounded px-2 py-1.5 text-left text-xs transition ${
                      supported
                        ? "cursor-pointer text-vc-text hover:bg-vc-raised"
                        : "cursor-not-allowed text-vc-faint"
                    }`}
                  >
                    <span className="flex flex-col">
                      <span>{meta.label}</span>
                      <span className="font-mono text-[0.58rem] text-vc-faint">{meta.hint}</span>
                    </span>
                    <input
                      type="checkbox"
                      checked={checked && supported}
                      disabled={!supported}
                      onChange={() => supported && toggleBuiltin(tool)}
                      className="h-3.5 w-3.5 cursor-pointer accent-vc-accent disabled:cursor-not-allowed"
                    />
                  </label>
                );
              })}
              {supportedBuiltins.length === 0 && (
                <p className="px-2 pt-1 font-mono text-[0.6rem] text-vc-faint">
                  Pick a provider that supports web tools (OpenAI / Claude API key / Gemini / xAI).
                </p>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function shortModel(m: string): string {
  // Strip provider prefix and trim long names so the chip stays compact.
  const trimmed = m.includes("/") ? m.split("/").pop()! : m;
  return trimmed.length > 16 ? `${trimmed.slice(0, 14)}...` : trimmed;
}

function shortProvider(label: string): string {
  return label
    .replace(" (Pro/Max)", " Pro")
    .replace(" (API key)", "")
    .replace(" (local)", "");
}
