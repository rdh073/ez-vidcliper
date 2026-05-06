/**
 * AgentProviderSwitch: small dropdown in the Agent pane header chyron
 * that lets the user pick the LLM provider + model for the current
 * session. Changing either re-creates the session via the parent's
 * key-based remount in App.tsx.
 *
 * Provider choices come from the backend catalog. "auto" lets the backend
 * pick the configured API-key provider, OAuth fallback, or Gemini fallback.
 */
import { useState } from "react";

import { useAgentProviderCatalog } from "../../hooks/useAgentProviderCatalog";

interface Props {
  provider: string;
  model: string;
  onChange: (provider: string, model: string) => void;
}

export function AgentProviderSwitch({ provider, model, onChange }: Props) {
  const [open, setOpen] = useState(false);
  const { providers, defaultModel, loadError } = useAgentProviderCatalog();
  const current = providers.find((p) => p.id === provider) ?? providers[0];
  const displayedModel = model || (provider === "auto" ? defaultModel : current.default_model);

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        title="Switch agent provider / model"
        aria-haspopup="menu"
        aria-expanded={open}
        className="flex items-center gap-1 rounded-sm border border-vc-border bg-vc-soft px-2 py-1 font-mono text-[0.6rem] text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
      >
        <span className="normal-case">{current.label}</span>
        {displayedModel && <span className="text-vc-faint">/ {shortModel(displayedModel)}</span>}
        <span className="text-vc-faint">Change</span>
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
            className="absolute right-0 top-full z-40 mt-1 w-60 max-h-[60vh] overflow-auto rounded-md border border-vc-borderStrong bg-vc-panel p-1 shadow-vc"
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
                    onChange(p.id, p.id === "auto" ? "" : nextModel);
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
                {p.id === provider && p.models.length > 0 && (
                  <ul className="mb-1 ml-2 mt-0.5 border-l border-vc-divider pl-2">
                    {p.models.map((m) => (
                      <li key={m}>
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            onChange(p.id, m);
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
                )}
              </div>
            ))}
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
