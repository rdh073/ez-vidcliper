import { useEffect, useState } from "react";

import { agentApi, type AgentProviderSpec } from "../lib/agent-api";

type ProviderOption = AgentProviderSpec & {
  default_model: string;
  models: string[];
};

const FALLBACK_PROVIDERS: ProviderOption[] = [
  { id: "auto", label: "Auto", default_model: "", models: [] },
];

export function useAgentProviderCatalog() {
  const [providers, setProviders] = useState<ProviderOption[]>(FALLBACK_PROVIDERS);
  const [defaultModel, setDefaultModel] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    agentApi.getProviderCatalog()
      .then((catalog) => {
        if (ignore) return;
        setProviders(
          catalog.providers.length > 0
            ? catalog.providers.map(normalizeProvider)
            : FALLBACK_PROVIDERS,
        );
        setDefaultModel(catalog.default_model || "");
        setLoadError(null);
      })
      .catch((error) => {
        if (!ignore) setLoadError(String(error));
      });
    return () => {
      ignore = true;
    };
  }, []);

  return { providers, defaultModel, loadError };
}

function normalizeProvider(provider: AgentProviderSpec): ProviderOption {
  return {
    ...provider,
    default_model: provider.default_model || "",
    models: provider.models ?? [],
  };
}
