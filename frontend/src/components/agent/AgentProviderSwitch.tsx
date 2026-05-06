/**
 * AgentProviderSwitch — small dropdown in the Agent pane header chyron
 * that lets the user pick the LLM provider + model for the current
 * session. Changing either re-creates the session via the parent's
 * key-based remount in App.tsx.
 *
 * Provider choices mirror backend `CreateAgentSessionRequest`. "auto"
 * lets the backend pick (claude_oauth if logged in, else gemini).
 */
import { useState } from "react";

interface Props {
  provider: string;
  model: string;
  onChange: (provider: string, model: string) => void;
}

interface ProviderSpec {
  id: string;
  label: string;
  /** Default model id for this provider; empty = let provider pick its own default. */
  defaultModel: string;
  /** A few common model alternatives the user can override to. */
  models: string[];
}

const PROVIDERS: ProviderSpec[] = [
  { id: "auto",           label: "Auto",                  defaultModel: "",
    models: [] },
  { id: "claude_oauth",   label: "Claude (Pro/Max)",      defaultModel: "claude-sonnet-4-6",
    models: ["claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-7"] },
  { id: "anthropic_api",  label: "Claude (API key)",      defaultModel: "claude-haiku-4-5",
    models: ["claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-7"] },
  { id: "gemini",         label: "Gemini",                defaultModel: "gemini-2.5-flash-lite",
    models: ["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"] },
  { id: "openai",         label: "OpenAI",                defaultModel: "gpt-4o-mini",
    models: ["gpt-4o-mini", "gpt-4o", "gpt-5"] },
  { id: "openrouter",     label: "OpenRouter",            defaultModel: "google/gemini-2.5-flash-lite",
    models: ["google/gemini-2.5-flash-lite", "anthropic/claude-haiku-4.5", "deepseek/deepseek-chat", "x-ai/grok-3"] },
  { id: "deepseek",       label: "DeepSeek",              defaultModel: "deepseek-chat",
    models: ["deepseek-chat", "deepseek-reasoner"] },
  { id: "qwen",           label: "Qwen",                  defaultModel: "qwen-plus",
    models: ["qwen-plus", "qwen-max", "qwen-flash"] },
  { id: "kimi",           label: "Kimi",                  defaultModel: "kimi-k2-0905-preview",
    models: ["kimi-k2-0905-preview", "moonshot-v1-128k"] },
  { id: "xai",            label: "xAI Grok",              defaultModel: "grok-3-mini",
    models: ["grok-3-mini", "grok-3", "grok-4-latest"] },
  { id: "minimax",        label: "MiniMax",               defaultModel: "MiniMax-M2",
    models: ["MiniMax-M2"] },
  { id: "ollama",         label: "Ollama (local)",        defaultModel: "",
    models: ["llama3.1:8b", "llama3.3:70b-instruct", "qwen2.5:7b", "deepseek-r1:8b"] },
];

export function AgentProviderSwitch({ provider, model, onChange }: Props) {
  const [open, setOpen] = useState(false);
  const current = PROVIDERS.find((p) => p.id === provider) ?? PROVIDERS[0];

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        title="Switch agent provider / model"
        aria-haspopup="menu"
        aria-expanded={open}
        className="flex items-center gap-1 rounded-sm border border-vc-border bg-vc-soft px-1.5 py-0.5 font-mono text-[0.6rem] tracking-[0.12em] text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
      >
        <span className="normal-case tracking-normal">{current.label}</span>
        {model && <span className="text-vc-faint">· {shortModel(model)}</span>}
        <span aria-hidden className="text-[0.6rem]">▾</span>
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
            {PROVIDERS.map((p) => (
              <div key={p.id} className="px-1">
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    onChange(p.id, p.defaultModel);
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
  return trimmed.length > 16 ? `${trimmed.slice(0, 14)}…` : trimmed;
}
