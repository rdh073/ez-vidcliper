"""Non-secret job-stack capability discovery and defaults.

This module owns the policy for choosing create_job transcriber / LLM
settings. Agent tools and future HTTP routes can call it without duplicating
provider readiness rules or reaching into UI route internals.
"""
from __future__ import annotations

from typing import Any

from .provider_status import (
    missing_for_llm_provider,
    missing_for_transcriber,
    ollama_kind,
)


JOB_DEFAULT_SETTING_KEYS: frozenset[str] = frozenset({
    "CLIPER_TRANSCRIBER",
    "CLIPER_LLM_PROVIDER",
    "CLIPER_LLM_MODEL",
})

_TRANSCRIBER_KIND: dict[str, str] = {
    "faster_whisper": "local",
    "fwhisper_remote": "external",
    "vexa": "external",
    "groq": "external",
    "openai_whisper": "external",
    "openai_gpt4o": "external",
    "openai_gpt4o_mini": "external",
}

_TRANSCRIBER_PREFERENCE: tuple[str, ...] = (
    "faster_whisper",
    "groq",
    "fwhisper_remote",
    "vexa",
    "openai_whisper",
    "openai_gpt4o_mini",
    "openai_gpt4o",
)

_PROVIDER_KIND: dict[str, str] = {
    "claude_oauth": "external",
    "anthropic_api": "external",
    "gemini": "external",
    "openai": "external",
    "openrouter": "external",
    "ollama": "local",
    "deepseek": "external",
    "qwen": "external",
    "kimi": "external",
    "xai": "external",
    "minimax": "external",
}

_PROVIDER_PREFERENCE: tuple[str, ...] = (
    "claude_oauth",
    "ollama",
    "anthropic_api",
    "gemini",
    "openai",
    "openrouter",
    "qwen",
    "kimi",
    "xai",
    "minimax",
    "deepseek",
)

_DEFAULT_MODEL_FALLBACKS: dict[str, str] = {
    "claude_oauth": "claude-haiku-4-5",
    "anthropic_api": "claude-haiku-4-5",
    "gemini": "gemini-2.5-flash-lite",
    "openai": "gpt-4o-mini",
    "openrouter": "google/gemini-2.5-flash-lite",
    "ollama": "gpt-oss:20b",
    "deepseek": "deepseek-chat",
    "qwen": "qwen-plus",
    "kimi": "kimi-k2-0905-preview",
    "xai": "grok-3-mini",
    "minimax": "MiniMax-M2",
}


def discover_job_capabilities(*, prefer_local: bool = True) -> dict[str, Any]:
    """Return non-secret readiness and create_job recommendations."""
    from .settings import get_settings

    settings = get_settings()
    transcribers = _transcriber_capabilities(settings)
    providers = _llm_provider_capabilities(settings)
    recommended_transcriber = _recommend_transcriber(settings, transcribers, prefer_local=prefer_local)
    recommended_provider = _recommend_llm_provider(settings, providers, prefer_local=prefer_local)
    model_value, model_source = _model_for_provider(settings, recommended_provider["name"])

    create_job_overrides: dict[str, Any] = {
        "transcriber": recommended_transcriber["name"],
        "llm_provider": recommended_provider["name"],
    }
    if model_value:
        create_job_overrides["llm_model"] = model_value

    return {
        "defaults": {
            "CLIPER_TRANSCRIBER": _default_setting_row(
                "CLIPER_TRANSCRIBER",
                (settings.CLIPER_TRANSCRIBER or "").strip() or "groq",
                "env" if settings.CLIPER_TRANSCRIBER else "built_in_default",
                missing_for_transcriber(
                    (settings.CLIPER_TRANSCRIBER or "").strip() or "groq",
                    settings,
                    include_runtime_dependencies=True,
                ),
            ),
            "CLIPER_LLM_PROVIDER": _default_setting_row(
                "CLIPER_LLM_PROVIDER",
                (settings.CLIPER_LLM_PROVIDER or "").strip() or recommended_provider["name"],
                "env" if settings.CLIPER_LLM_PROVIDER else "recommended_auto",
                missing_for_llm_provider(
                    (settings.CLIPER_LLM_PROVIDER or "").strip() or recommended_provider["name"],
                    settings,
                ),
            ),
            "CLIPER_LLM_MODEL": _default_setting_row(
                "CLIPER_LLM_MODEL",
                (settings.CLIPER_LLM_MODEL or "").strip() or model_value,
                "env" if settings.CLIPER_LLM_MODEL else model_source,
                [],
            ),
        },
        "transcribers": transcribers,
        "llm_providers": providers,
        "recommendation": {
            "create_job_overrides": create_job_overrides,
            "reason": [
                recommended_transcriber["reason"],
                recommended_provider["reason"],
                f"model={model_value or 'provider default'} from {model_source}",
            ],
            "prefer_local": prefer_local,
        },
        "security": {
            "secret_values_returned": False,
            "env_values_limited_to": sorted(JOB_DEFAULT_SETTING_KEYS),
        },
    }


def apply_job_default_settings(raw_patch: dict[str, Any]) -> dict[str, Any]:
    """Persist allowed non-secret job defaults and return refreshed capability state."""
    if not isinstance(raw_patch, dict):
        return {"error": "patch must be an object"}

    rejected = sorted(str(k) for k in raw_patch if str(k) not in JOB_DEFAULT_SETTING_KEYS)
    if rejected:
        return {
            "error": (
                "Only CLIPER_TRANSCRIBER, CLIPER_LLM_PROVIDER, and "
                "CLIPER_LLM_MODEL can be changed from chat. Use Settings "
                "for credentials or other keys."
            ),
            "rejected_keys": rejected,
            "allowed_keys": sorted(JOB_DEFAULT_SETTING_KEYS),
            "security": {"secret_values_returned": False, "secret_keys_allowed": False},
        }

    cleaned: dict[str, str | None] = {}
    for key, value in raw_patch.items():
        name = str(key)
        if value is None:
            cleaned[name] = None
            continue
        if not isinstance(value, str):
            return {"error": f"value for {name} must be a string or null"}
        stripped = value.strip()
        cleaned[name] = stripped or None

    error = _validate_job_default_patch(cleaned)
    if error:
        return error
    if not cleaned:
        return {"error": "patch is empty"}

    from .settings import apply_env_patch, get_settings, redact

    try:
        applied = apply_env_patch(cleaned)
    except ValueError as exc:
        return {"error": str(exc)}

    from .settings_reload import bust_settings_caches

    bust_settings_caches()
    settings = get_settings()
    state = {
        key: {
            **redact(key, getattr(settings, key, None)),
            "key": key,
            "secret": False,
        }
        for key in sorted(JOB_DEFAULT_SETTING_KEYS)
    }

    return {
        "applied": sorted(applied.keys()),
        "settings": state,
        "capabilities": discover_job_capabilities(prefer_local=True)["recommendation"],
        "security": {
            "secret_values_returned": False,
            "secret_keys_allowed": False,
            "persisted_to_env_local": True,
        },
    }


def _default_setting_row(key: str, value: str, source: str, missing: list[str]) -> dict[str, Any]:
    return {
        "key": key,
        "value": value or None,
        "source": source,
        "ready": not missing,
        "missing": missing,
    }


def _transcriber_capabilities(settings: Any) -> list[dict[str, Any]]:
    from pipeline.transcribers import available, supports_word_timestamps

    registered = set(available())
    ordered = [name for name in _TRANSCRIBER_PREFERENCE if name in registered]
    ordered.extend(sorted(registered - set(ordered)))
    selected = (settings.CLIPER_TRANSCRIBER or "").strip() or "groq"

    rows: list[dict[str, Any]] = []
    for name in ordered:
        missing = missing_for_transcriber(name, settings, include_runtime_dependencies=True)
        supports_words = supports_word_timestamps(name)
        rows.append({
            "name": name,
            "kind": _TRANSCRIBER_KIND.get(name, "external"),
            "selected": name == selected,
            "ready": not missing,
            "missing": missing,
            "supports_word_timestamps": supports_words,
            "karaoke_safe": supports_words,
        })
    return rows


def _llm_provider_capabilities(settings: Any) -> list[dict[str, Any]]:
    from pipeline.llm_providers import available

    registered = set(available())
    ordered = [name for name in _PROVIDER_PREFERENCE if name in registered]
    ordered.extend(sorted(registered - set(ordered)))
    selected = (settings.CLIPER_LLM_PROVIDER or "").strip()

    rows: list[dict[str, Any]] = []
    for name in ordered:
        missing = missing_for_llm_provider(name, settings)
        default_model, model_source = _model_for_provider(settings, name)
        kind = _PROVIDER_KIND.get(name, "external")
        if name == "ollama":
            kind = ollama_kind(settings)
        rows.append({
            "name": name,
            "kind": kind,
            "selected": name == selected,
            "ready": not missing,
            "missing": missing,
            "default_model": default_model or None,
            "model_source": model_source,
        })
    return rows


def _recommend_transcriber(
    settings: Any,
    rows: list[dict[str, Any]],
    *,
    prefer_local: bool,
) -> dict[str, Any]:
    explicit = (settings.CLIPER_TRANSCRIBER or "").strip()
    by_name = {row["name"]: row for row in rows}
    if explicit and by_name.get(explicit, {}).get("ready"):
        return {**by_name[explicit], "reason": f"using explicit CLIPER_TRANSCRIBER={explicit}"}

    candidates = [row for row in rows if row["ready"] and row["supports_word_timestamps"]]
    if prefer_local:
        local = next((row for row in candidates if row["kind"] == "local"), None)
        if local is not None:
            return {**local, "reason": f"recommended {local['name']} because it is local and karaoke-safe"}

    for name in _TRANSCRIBER_PREFERENCE:
        row = by_name.get(name)
        if row and row["ready"] and row["supports_word_timestamps"]:
            return {**row, "reason": f"recommended {name} because it is ready and karaoke-safe"}

    selected = by_name.get(explicit or "groq") or (rows[0] if rows else {"name": "groq"})
    return {**selected, "reason": f"no ready transcriber found; {selected['name']} needs configuration"}


def _recommend_llm_provider(
    settings: Any,
    rows: list[dict[str, Any]],
    *,
    prefer_local: bool,
) -> dict[str, Any]:
    explicit = (settings.CLIPER_LLM_PROVIDER or "").strip()
    by_name = {row["name"]: row for row in rows}
    if explicit and by_name.get(explicit, {}).get("ready"):
        return {**by_name[explicit], "reason": f"using explicit CLIPER_LLM_PROVIDER={explicit}"}

    if prefer_local and by_name.get("ollama", {}).get("ready"):
        return {
            **by_name["ollama"],
            "reason": "recommended ollama because it is local/keyless; verify the host has the model pulled",
        }

    for name in ("claude_oauth", "anthropic_api", "gemini", "openai", "openrouter", "qwen", "kimi", "xai", "minimax"):
        row = by_name.get(name)
        if row and row["ready"]:
            return {**row, "reason": f"recommended {name} because its credentials are configured"}

    if by_name.get("ollama", {}).get("ready"):
        return {**by_name["ollama"], "reason": "recommended ollama because no configured API-key provider was found"}

    selected = by_name.get(explicit or "gemini") or (rows[0] if rows else {"name": "gemini"})
    return {**selected, "reason": f"no ready LLM provider found; {selected['name']} needs configuration"}


def _model_for_provider(settings: Any, provider: str) -> tuple[str, str]:
    explicit = (settings.CLIPER_LLM_MODEL or "").strip()
    if explicit:
        return explicit, "CLIPER_LLM_MODEL"
    return _DEFAULT_MODEL_FALLBACKS.get(provider, ""), "provider_default"


def _validate_job_default_patch(cleaned: dict[str, str | None]) -> dict[str, Any] | None:
    from pipeline.llm_providers import available as llm_available
    from pipeline.transcribers import available as transcriber_available

    transcribers = set(transcriber_available())
    providers = set(llm_available())
    transcriber = cleaned.get("CLIPER_TRANSCRIBER")
    provider = cleaned.get("CLIPER_LLM_PROVIDER")
    model = cleaned.get("CLIPER_LLM_MODEL")

    if transcriber and transcriber not in transcribers:
        return {
            "error": f"Unknown transcriber: {transcriber}",
            "available": sorted(transcribers),
        }
    if provider and provider not in providers:
        return {
            "error": f"Unknown LLM provider: {provider}",
            "available": sorted(providers),
            "hint": "If this is a model id, put it in CLIPER_LLM_MODEL and choose a real CLIPER_LLM_PROVIDER.",
        }
    if model and len(model) > 120:
        return {"error": "CLIPER_LLM_MODEL must be 120 characters or fewer"}
    return None
