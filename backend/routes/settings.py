"""Settings routes — read the resolved config, write hot-reloadable patches.

GET /settings returns the resolved env state grouped by section, with
secrets redacted. PATCH /settings accepts a partial dict of keys + values,
validates against the allow-list, persists to .env.local, mutates
os.environ, and busts the in-process caches that depend on those keys
(provider catalog, claude_oauth bearer, agent runtime selection).

Storage paths and credential file locations are deliberately NOT in the
PATCH allow-list — changing them mid-process leaves stale handles open
or strands active jobs. Those keys still require an explicit backend
restart.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..settings import (
    ALLOWED_PATCH_KEYS,
    SECRET_KEYS,
    all_known_keys,
    apply_env_patch,
    get_settings,
    redact,
)


router = APIRouter(tags=["settings"], prefix="/settings")


# Sections control the modal layout — each key appears in exactly one section.
# The order here is the order the modal renders tabs in.
_SECTIONS: dict[str, list[str]] = {
    "providers": [
        "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
        "OPENROUTER_API_KEY", "XAI_API_KEY", "DEEPSEEK_API_KEY",
        "DASHSCOPE_API_KEY", "QWEN_API_KEY", "MOONSHOT_API_KEY",
        "KIMI_API_KEY", "MINIMAX_API_KEY",
        "CLIPER_LLM_PROVIDER", "CLIPER_LLM_MODEL",
        "CLIPER_AGENT_RUNTIME",
        "CLIPER_PROMPT_REFINER_PROVIDER", "CLIPER_PROMPT_REFINER_MODEL",
    ],
    "transcription": [
        "GROQ_API_KEY",
        "CLIPER_TRANSCRIBER",
        "CLIPER_FW_MODEL", "CLIPER_FW_DEVICE",
        "CLIPER_FW_COMPUTE", "CLIPER_FW_LANGUAGE",
    ],
    "external": [
        "PEXELS_API_KEY",
        "CLIPER_OLLAMA_HOST",
        "CLIPER_DASHSCOPE_BASE_URL", "CLIPER_MINIMAX_BASE_URL",
        "CLIPER_MOONSHOT_BASE_URL",
        "CLIPER_YTVID_BASE_URL", "CLIPER_YTVID_TIMEOUT",
    ],
    "advanced": [
        # Read-only in the UI — these are restart-required keys, surfaced
        # so the user can SEE the values without granting them PATCH access.
        "CLIPER_BROLL_DIR", "CLIPER_UPLOAD_DIR",
        "CLIPER_SCRFD_MODEL", "CLIPER_CLAUDE_CREDS",
    ],
}


# Enum-shaped keys: the route advertises a closed-set option list so the
# frontend renders a dropdown instead of free text. Values mirror the
# Literal[...] types in pipeline / backend.schemas — keep these in sync if
# new providers / transcribers / runtime modes land.
#
# Models (CLIPER_LLM_MODEL etc.) stay free-text because the valid set
# depends on the chosen provider — that lookup happens via /agent/providers
# instead, where the dropdown lives in the agent panel.
_PROVIDER_NAMES = [
    "claude_oauth", "anthropic_api", "gemini", "openai", "openrouter",
    "ollama", "deepseek", "qwen", "kimi", "xai", "minimax",
]

OPTIONS_BY_KEY: dict[str, list[str]] = {
    "CLIPER_LLM_PROVIDER":            _PROVIDER_NAMES,
    "CLIPER_PROMPT_REFINER_PROVIDER": _PROVIDER_NAMES,
    "CLIPER_TRANSCRIBER": [
        "groq", "faster_whisper", "vexa",
        "openai_whisper", "openai_gpt4o", "openai_gpt4o_mini",
    ],
    "CLIPER_AGENT_RUNTIME": ["auto", "live", "stub"],
    "CLIPER_FW_DEVICE":     ["auto", "cuda", "cpu"],
    "CLIPER_FW_COMPUTE":    ["auto", "float16", "int8_float16", "int8", "float32"],
}


class SettingsPatchRequest(BaseModel):
    """Partial settings update. Each value is the new string (or null to
    clear). Keys must be in ALLOWED_PATCH_KEYS; the route raises 422 on
    any disallowed key so the client gets a clear error rather than a
    silent no-op."""
    patch: dict[str, str | None] = Field(
        ...,
        description="Subset of settings to update. null clears the key.",
    )


def _serialize_setting(key: str) -> dict[str, Any]:
    """Render one settings entry for GET responses."""
    settings = get_settings()
    raw = getattr(settings, key, None)
    payload = redact(key, raw)
    payload["key"] = key
    payload["secret"] = key in SECRET_KEYS
    payload["editable"] = key in ALLOWED_PATCH_KEYS
    if key in OPTIONS_BY_KEY:
        payload["options"] = list(OPTIONS_BY_KEY[key])
    return payload


@router.get("")
def get_settings_route() -> dict[str, Any]:
    """Return the resolved settings grouped by section.

    Response shape:
      {
        "sections": {
          "providers":     [{key, set, value|preview, secret, editable}, ...],
          "transcription": [...],
          "external":      [...],
          "advanced":      [...],
        },
        "allowed_patch_keys": [...],
      }
    """
    sections: dict[str, list[dict[str, Any]]] = {}
    seen: set[str] = set()
    for section, keys in _SECTIONS.items():
        sections[section] = [_serialize_setting(k) for k in keys]
        seen.update(keys)

    # Surface any modeled key we forgot to assign to a section so the UI
    # can render it under "advanced". Beats silent omission.
    leftovers = [k for k in all_known_keys() if k not in seen]
    if leftovers:
        sections.setdefault("advanced", []).extend(_serialize_setting(k) for k in leftovers)

    return {
        "sections": sections,
        "allowed_patch_keys": sorted(ALLOWED_PATCH_KEYS),
    }


@router.patch("")
def patch_settings_route(payload: SettingsPatchRequest) -> dict[str, Any]:
    """Apply a partial settings patch.

    1. apply_env_patch validates keys + mutates os.environ + writes
       .env.local. Raises ValueError on disallowed keys, surfaced as 422.
    2. _bust_caches clears in-process caches that depend on the patched
       keys so the next request sees the new state. No restart needed.
    3. Returns the new resolved settings (same shape as GET) so the UI
       can re-render without a second round-trip.
    """
    try:
        applied = apply_env_patch(payload.patch)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    _bust_caches(applied.keys())
    return {
        "applied": list(applied.keys()),
        **get_settings_route(),
    }


def _bust_caches(_keys) -> None:
    """Clear any in-process cache that depends on env state.

    Hooked from PATCH /settings so credential / provider changes take
    effect immediately. Imports are lazy to avoid circular wiring at
    module import time.
    """
    # Provider catalog cache (model lists fetched once per provider, ~10min TTL).
    try:
        from .agent import _model_catalog_cache
        _model_catalog_cache.clear()
    except Exception:
        pass

    # Agent runtime sentinel — CLIPER_AGENT_RUNTIME=auto re-evaluates next
    # call. Existing in-flight sessions keep their old runtime; new ones
    # pick up the new resolution.
    try:
        from ..agent.runtime import reset_runtime
        reset_runtime()
    except Exception:
        pass
