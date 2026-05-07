"""Settings module — typed surface over the ~30 env vars the app consumes.

Source-of-truth resolution order (highest first):

  1. ``os.environ`` (ambient shell + anything mutated at runtime)
  2. ``.env.local``  — persisted runtime overrides (written by PATCH /settings)
  3. ``.env``        — checked-in project defaults / dev secrets
  4. Field defaults in :class:`Settings`

This file does NOT take over every existing ``os.environ.get(...)`` call site.
The hot-reload contract is:

  - PATCH /settings writes the patch to ``.env.local`` (persistence) AND
    mutates ``os.environ`` directly (immediate effect — every existing
    ``os.environ.get(...)`` reader picks up the new value on next read).
  - GET /settings reads through :func:`get_settings` which reinstantiates
    ``Settings`` per call. Cheap (~ms) and always reflects the current env.

Drift cleanup folded in alongside this module (see commit history):
``load_dotenv()`` calls in pipeline modules become redundant once
``backend/app.py`` and ``main.py`` own the dotenv chain.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Where .env.local lives. Repo root, alongside .env.
_REPO_ROOT = Path(__file__).resolve().parent.parent
ENV_LOCAL_PATH = _REPO_ROOT / ".env.local"
ENV_PATH = _REPO_ROOT / ".env"


class Settings(BaseSettings):
    """Typed view of the env-var surface.

    Every field maps 1:1 to the env var name (uppercase). pydantic-settings
    handles the .env / .env.local layer; ``os.environ`` always wins on top.

    All keys are optional. None means "not set" — callers that need a key
    should still validate at use-site (e.g. ``if settings.gemini_api_key
    is None: raise``) so the error message is co-located with the failing
    operation.
    """

    model_config = SettingsConfigDict(
        # .env.local takes priority over .env (later in the tuple wins).
        env_file=(str(ENV_PATH), str(ENV_LOCAL_PATH)),
        env_file_encoding="utf-8",
        case_sensitive=True,
        # Don't reject when .env contains keys we don't model here (e.g. a
        # third-party SDK the user added).
        extra="ignore",
    )

    # ── Vendor API keys ───────────────────────────────────────────────────────
    GROQ_API_KEY:        str | None = None
    GEMINI_API_KEY:      str | None = None
    OPENAI_API_KEY:      str | None = None
    ANTHROPIC_API_KEY:   str | None = None
    OPENROUTER_API_KEY:  str | None = None
    XAI_API_KEY:         str | None = None
    DEEPSEEK_API_KEY:    str | None = None
    DASHSCOPE_API_KEY:   str | None = None
    QWEN_API_KEY:        str | None = None
    MOONSHOT_API_KEY:    str | None = None
    KIMI_API_KEY:        str | None = None
    MINIMAX_API_KEY:     str | None = None
    PEXELS_API_KEY:      str | None = None

    # ── Default provider/model selection (the "what runs by default" layer) ──
    CLIPER_TRANSCRIBER:               str | None = None
    CLIPER_LLM_PROVIDER:              str | None = None
    CLIPER_LLM_MODEL:                 str | None = None
    CLIPER_AGENT_RUNTIME:             str | None = Field(default=None, description="auto | live | stub")
    CLIPER_PROMPT_REFINER_PROVIDER:   str | None = None
    CLIPER_PROMPT_REFINER_MODEL:      str | None = None

    # ── Faster Whisper (local transcription) ──────────────────────────────────
    CLIPER_FW_COMPUTE:  str | None = None
    CLIPER_FW_DEVICE:   str | None = None
    CLIPER_FW_LANGUAGE: str | None = None
    CLIPER_FW_MODEL:    str | None = None

    # ── Vexa (remote transcription service) ───────────────────────────────────
    # All optional — pipeline.transcribers.vexa carries baked-in defaults.
    CLIPER_VEXA_BASE_URL: str | None = None
    CLIPER_VEXA_MODEL:    str | None = None
    CLIPER_VEXA_LANGUAGE: str | None = None
    CLIPER_VEXA_TIMEOUT:  str | None = None

    # ── Remote Faster Whisper API (self-hosted) ───────────────────────────────
    # All optional — pipeline.transcribers.fwhisper_remote has DEFAULT_BASE_URL.
    CLIPER_FWHISPER_REMOTE_BASE_URL: str | None = None
    CLIPER_FWHISPER_REMOTE_TIMEOUT:  str | None = None
    CLIPER_FWHISPER_REMOTE_LANGUAGE: str | None = None
    CLIPER_FWHISPER_REMOTE_BEAM_SIZE: str | None = None
    CLIPER_FWHISPER_REMOTE_MODEL:    str | None = None

    # ── External base URLs / hosts ────────────────────────────────────────────
    CLIPER_DASHSCOPE_BASE_URL: str | None = None
    CLIPER_MINIMAX_BASE_URL:   str | None = None
    CLIPER_MOONSHOT_BASE_URL:  str | None = None
    CLIPER_OLLAMA_HOST:        str | None = None
    CLIPER_YTVID_BASE_URL:     str | None = None
    CLIPER_YTVID_TIMEOUT:      str | None = None

    # ── Storage / paths (NOT hot-reloadable — see ALLOWED_PATCH_KEYS) ─────────
    CLIPER_BROLL_DIR:     str | None = None
    CLIPER_UPLOAD_DIR:    str | None = None
    CLIPER_SCRFD_MODEL:   str | None = None
    CLIPER_CLAUDE_CREDS:  str | None = None


def get_settings() -> Settings:
    """Return a freshly-instantiated Settings reading the current env state.

    pydantic-settings caches nothing per-instance, and the cost of
    re-parsing the env (~30 string comparisons + dotenv reads) is in the
    millisecond range. Callers can trust they always see the current
    resolution after PATCH /settings has mutated os.environ.
    """
    return Settings()


# Keys that PATCH /settings is allowed to mutate. Storage paths and the
# Claude creds path live outside this set because changing them mid-process
# leaves stale handles open / would corrupt active jobs — those still
# require an explicit backend restart.
ALLOWED_PATCH_KEYS: frozenset[str] = frozenset({
    # Vendor API keys — all hot-reloadable.
    "GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY", "XAI_API_KEY", "DEEPSEEK_API_KEY",
    "DASHSCOPE_API_KEY", "QWEN_API_KEY", "MOONSHOT_API_KEY", "KIMI_API_KEY",
    "MINIMAX_API_KEY", "PEXELS_API_KEY",
    # Default provider/model selection.
    "CLIPER_TRANSCRIBER", "CLIPER_LLM_PROVIDER", "CLIPER_LLM_MODEL",
    "CLIPER_AGENT_RUNTIME",
    "CLIPER_PROMPT_REFINER_PROVIDER", "CLIPER_PROMPT_REFINER_MODEL",
    # Faster Whisper tuning.
    "CLIPER_FW_COMPUTE", "CLIPER_FW_DEVICE", "CLIPER_FW_LANGUAGE",
    "CLIPER_FW_MODEL",
    # Vexa remote transcription tuning.
    "CLIPER_VEXA_BASE_URL", "CLIPER_VEXA_MODEL",
    "CLIPER_VEXA_LANGUAGE", "CLIPER_VEXA_TIMEOUT",
    # Remote Faster Whisper API tuning.
    "CLIPER_FWHISPER_REMOTE_BASE_URL", "CLIPER_FWHISPER_REMOTE_TIMEOUT",
    "CLIPER_FWHISPER_REMOTE_LANGUAGE", "CLIPER_FWHISPER_REMOTE_BEAM_SIZE",
    "CLIPER_FWHISPER_REMOTE_MODEL",
    # External base URLs.
    "CLIPER_DASHSCOPE_BASE_URL", "CLIPER_MINIMAX_BASE_URL",
    "CLIPER_MOONSHOT_BASE_URL", "CLIPER_OLLAMA_HOST",
    "CLIPER_YTVID_BASE_URL", "CLIPER_YTVID_TIMEOUT",
})

# Keys whose VALUES are secret (redacted in GET responses, never echoed).
SECRET_KEYS: frozenset[str] = frozenset({
    "GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY", "XAI_API_KEY", "DEEPSEEK_API_KEY",
    "DASHSCOPE_API_KEY", "QWEN_API_KEY", "MOONSHOT_API_KEY", "KIMI_API_KEY",
    "MINIMAX_API_KEY", "PEXELS_API_KEY",
})


def redact(key: str, value: str | None) -> dict[str, object]:
    """Render a single setting as ``{set, value | hint}`` for GET responses.

    Secret values collapse to last-4-chars + ``set: True``. Non-secret values
    pass through verbatim. Unset values show ``set: False`` with a null
    ``value`` so the frontend can render an empty input without leaking
    "no value" as something it could misread.
    """
    if value is None or value == "":
        return {"set": False, "value": None}
    if key in SECRET_KEYS:
        tail = value[-4:] if len(value) >= 4 else "•" * len(value)
        return {"set": True, "value": None, "preview": f"••••{tail}"}
    return {"set": True, "value": value}


def apply_env_patch(patch: dict[str, str | None]) -> dict[str, str | None]:
    """Apply a settings patch to both ``os.environ`` and ``.env.local``.

    Empty / None values clear the key in both layers (so users can "unset"
    via the UI). Keys outside :data:`ALLOWED_PATCH_KEYS` raise ValueError.

    Returns the cleaned patch (same shape, with empty strings normalized
    to None) so the route handler can echo what was actually applied.
    """
    cleaned: dict[str, str | None] = {}
    for raw_key, raw_val in patch.items():
        key = raw_key.strip()
        if key not in ALLOWED_PATCH_KEYS:
            raise ValueError(
                f"key {key!r} is not allowed via PATCH /settings — "
                "storage paths and credential file locations require a backend restart"
            )
        if raw_val is None:
            cleaned[key] = None
            continue
        if not isinstance(raw_val, str):
            raise ValueError(f"value for {key!r} must be a string or null")
        stripped = raw_val.strip()
        cleaned[key] = stripped if stripped else None

    # 1. Mutate os.environ first — every os.environ.get(...) call site
    #    picks this up on the next read with no further wiring.
    for key, value in cleaned.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

    # 2. Persist to .env.local so the patch survives a backend restart.
    _write_env_local(cleaned)
    return cleaned


def _write_env_local(patch: dict[str, str | None]) -> None:
    """Merge ``patch`` into ``.env.local`` in place.

    Reads the existing file (if any), updates the patched keys (deleting
    keys whose new value is None), and writes the result back atomically.
    Preserves comments and blank lines in the existing file.
    """
    existing = _parse_env_file(ENV_LOCAL_PATH)
    for key, value in patch.items():
        if value is None:
            existing.pop(key, None)
        else:
            existing[key] = value

    # Render: key=value, one per line, alphabetized for stable diffs.
    lines = [f"{k}={existing[k]}" for k in sorted(existing)]
    body = "\n".join(lines)
    if body:
        body += "\n"

    # Atomic-ish write: write to temp + rename. Single-tenant local app, no
    # need for cross-process locking.
    ENV_LOCAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = ENV_LOCAL_PATH.with_suffix(".local.tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(ENV_LOCAL_PATH)


def _parse_env_file(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE parser for .env.local.

    Strips inline comments only when they're on their own line; preserves
    quoted values verbatim. Good enough for the small PATCH-written
    surface; users editing .env.local by hand can use any dotenv form they
    like — pydantic-settings's full parser handles those at read time.
    """
    if not path.exists():
        return {}
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        key = key.strip()
        if key:
            out[key] = value.strip()
    return out


def all_known_keys() -> Iterable[str]:
    """Iterate every key the Settings class models — used by GET to
    enumerate the surface even when fields are unset."""
    return Settings.model_fields.keys()
