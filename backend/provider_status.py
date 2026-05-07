"""Shared non-secret readiness checks for transcribers and LLM providers."""
from __future__ import annotations

from importlib.util import find_spec
from typing import Any


TRANSCRIBER_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "groq": ("GROQ_API_KEY",),
    "faster_whisper": (),
    "vexa": (),
    "fwhisper_remote": (),
    "openai_whisper": ("OPENAI_API_KEY",),
    "openai_gpt4o": ("OPENAI_API_KEY",),
    "openai_gpt4o_mini": ("OPENAI_API_KEY",),
}


def setting_has_value(settings: Any, key: str) -> bool:
    return bool(str(getattr(settings, key, "") or "").strip())


def missing_for_transcriber(
    name: str,
    settings: Any,
    *,
    include_runtime_dependencies: bool = False,
) -> list[str]:
    missing = [key for key in TRANSCRIBER_REQUIREMENTS.get(name, ()) if not setting_has_value(settings, key)]
    if not include_runtime_dependencies:
        return missing
    if name == "faster_whisper" and find_spec("faster_whisper") is None:
        missing.append("python package faster-whisper")
    if name in {"vexa", "fwhisper_remote"} and find_spec("httpx") is None:
        missing.append("python package httpx")
    return missing


def missing_for_llm_provider(name: str, settings: Any) -> list[str]:
    if name == "ollama":
        return []
    if name == "claude_oauth":
        from pipeline._claude_oauth_auth import is_available as _claude_logged_in
        if _claude_logged_in():
            return []
        return ["CLIPER_CLAUDE_CREDS (run `claude` to log in)"]

    from pipeline.llm_providers import _API_KEY_PROVIDER_ENVS  # type: ignore[attr-defined]

    for provider, env_names in _API_KEY_PROVIDER_ENVS:
        if provider != name:
            continue
        if any(setting_has_value(settings, key) for key in env_names):
            return []
        return list(env_names)
    return []


def llm_provider_configured(provider: str, settings: Any) -> bool:
    return not missing_for_llm_provider(provider, settings)


def ollama_kind(settings: Any) -> str:
    raw = str(getattr(settings, "CLIPER_OLLAMA_HOST", "") or "").strip()
    if not raw:
        return "local"
    try:
        from urllib.parse import urlparse
        host = (urlparse(raw).hostname or raw).lower()
    except Exception:
        host = raw.lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.startswith("127."):
        return "local"
    return "external"
