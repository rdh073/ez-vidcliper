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

import os
import time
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
        "CLIPER_VEXA_BASE_URL", "CLIPER_VEXA_MODEL",
        "CLIPER_VEXA_LANGUAGE", "CLIPER_VEXA_TIMEOUT",
        "CLIPER_FWHISPER_REMOTE_BASE_URL", "CLIPER_FWHISPER_REMOTE_MODEL",
        "CLIPER_FWHISPER_REMOTE_LANGUAGE", "CLIPER_FWHISPER_REMOTE_BEAM_SIZE",
        "CLIPER_FWHISPER_REMOTE_TIMEOUT",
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
# Each option carries a `kind` so the frontend can render local-vs-external
# optgroups. "local" = runs in-process on the user's machine; nothing
# leaves the box. "external" = phones home to a remote service; audio /
# prompts cross the network. Plain options have no kind label and render
# under a single un-grouped list.
_PROVIDER_OPTIONS: list[dict[str, str]] = [
    # Local first so users see the no-network option at the top.
    {"value": "ollama",        "kind": "local"},
    # External — frontier model houses.
    {"value": "claude_oauth",  "kind": "external"},
    {"value": "anthropic_api", "kind": "external"},
    {"value": "openai",        "kind": "external"},
    {"value": "gemini",        "kind": "external"},
    # External — OpenAI-API-compatible vendors.
    {"value": "openrouter",    "kind": "external"},
    {"value": "deepseek",      "kind": "external"},
    {"value": "xai",           "kind": "external"},
    {"value": "qwen",          "kind": "external"},
    {"value": "kimi",          "kind": "external"},
    {"value": "minimax",       "kind": "external"},
]

# Whisper-supported language codes (BCP-47 / ISO 639-1) with display names.
# Used by the CLIPER_FW_LANGUAGE / CLIPER_VEXA_LANGUAGE /
# CLIPER_FWHISPER_REMOTE_LANGUAGE datalists so users can search by code
# (e.g. "id") OR by name (e.g. "indonesian"). Frontend renders
# "<option value=id>id — Indonesian</option>" so the visible label carries
# both — modern browsers (Chrome, Firefox) filter the autocomplete against
# both the value and the option text.
_WHISPER_LANGUAGES: list[tuple[str, str]] = [
    ("auto", "autodetect"),
    ("af", "Afrikaans"), ("am", "Amharic"), ("ar", "Arabic"),
    ("as", "Assamese"), ("az", "Azerbaijani"), ("ba", "Bashkir"),
    ("be", "Belarusian"), ("bg", "Bulgarian"), ("bn", "Bengali"),
    ("bo", "Tibetan"), ("br", "Breton"), ("bs", "Bosnian"),
    ("ca", "Catalan"), ("cs", "Czech"), ("cy", "Welsh"),
    ("da", "Danish"), ("de", "German"), ("el", "Greek"),
    ("en", "English"), ("es", "Spanish"), ("et", "Estonian"),
    ("eu", "Basque"), ("fa", "Persian"), ("fi", "Finnish"),
    ("fo", "Faroese"), ("fr", "French"), ("gl", "Galician"),
    ("gu", "Gujarati"), ("ha", "Hausa"), ("haw", "Hawaiian"),
    ("he", "Hebrew"), ("hi", "Hindi"), ("hr", "Croatian"),
    ("ht", "Haitian Creole"), ("hu", "Hungarian"), ("hy", "Armenian"),
    ("id", "Indonesian"), ("is", "Icelandic"), ("it", "Italian"),
    ("ja", "Japanese"), ("jw", "Javanese"), ("ka", "Georgian"),
    ("kk", "Kazakh"), ("km", "Khmer"), ("kn", "Kannada"),
    ("ko", "Korean"), ("la", "Latin"), ("lb", "Luxembourgish"),
    ("ln", "Lingala"), ("lo", "Lao"), ("lt", "Lithuanian"),
    ("lv", "Latvian"), ("mg", "Malagasy"), ("mi", "Maori"),
    ("mk", "Macedonian"), ("ml", "Malayalam"), ("mn", "Mongolian"),
    ("mr", "Marathi"), ("ms", "Malay"), ("mt", "Maltese"),
    ("my", "Burmese"), ("ne", "Nepali"), ("nl", "Dutch"),
    ("nn", "Norwegian Nynorsk"), ("no", "Norwegian"), ("oc", "Occitan"),
    ("pa", "Punjabi"), ("pl", "Polish"), ("ps", "Pashto"),
    ("pt", "Portuguese"), ("ro", "Romanian"), ("ru", "Russian"),
    ("sa", "Sanskrit"), ("sd", "Sindhi"), ("si", "Sinhala"),
    ("sk", "Slovak"), ("sl", "Slovenian"), ("sn", "Shona"),
    ("so", "Somali"), ("sq", "Albanian"), ("sr", "Serbian"),
    ("su", "Sundanese"), ("sv", "Swedish"), ("sw", "Swahili"),
    ("ta", "Tamil"), ("te", "Telugu"), ("tg", "Tajik"),
    ("th", "Thai"), ("tk", "Turkmen"), ("tl", "Filipino"),
    ("tr", "Turkish"), ("tt", "Tatar"), ("uk", "Ukrainian"),
    ("ur", "Urdu"), ("uz", "Uzbek"), ("vi", "Vietnamese"),
    ("yi", "Yiddish"), ("yo", "Yoruba"), ("yue", "Cantonese"),
    ("zh", "Chinese"),
]

_LANGUAGE_OPTIONS: list[dict[str, str]] = [
    {"value": code, "label": f"{code} — {name}"}
    for code, name in _WHISPER_LANGUAGES
]

# Faster-Whisper supported model tags. The local provider downloads these
# automatically from HuggingFace; remote / vexa servers may have a subset
# baked in. Users can still type a custom tag (e.g. a fine-tune they
# pushed to HF) — datalist allows free-text fallback.
_FW_MODEL_TAGS: list[str] = [
    "tiny", "tiny.en",
    "base", "base.en",
    "small", "small.en",
    "medium", "medium.en",
    "large-v2", "large-v3", "large-v3-turbo",
    "distil-small.en", "distil-medium.en", "distil-large-v3",
]

# Vexa publishes a smaller hand-curated set; rather than couple to whatever
# the operator has pre-loaded, we surface a sensible default subset and
# fall through to free-text for custom builds.
_VEXA_MODEL_TAGS: list[str] = [
    "large-v3-turbo", "large-v3", "medium", "small", "tiny",
]

# Beam-size sentinel: "auto" maps to "no beam_size param sent" so the
# remote server uses its own default. Treated specially in
# pipeline.transcribers.fwhisper_remote._request_fields.
_FWHISPER_BEAM_SIZE_OPTIONS: list[str] = ["auto", "1", "3", "5", "10"]


_TRANSCRIBER_OPTIONS: list[dict[str, str]] = [
    {"value": "faster_whisper",    "kind": "local"},
    {"value": "fwhisper_remote",   "kind": "external"},
    {"value": "vexa",              "kind": "external"},
    {"value": "groq",              "kind": "external"},
    {"value": "openai_whisper",    "kind": "external"},
    {"value": "openai_gpt4o",      "kind": "external"},
    {"value": "openai_gpt4o_mini", "kind": "external"},
]

# OPTIONS_BY_KEY values are list[str | dict] — strings stay as plain
# options (no kind), dicts opt into local/external grouping. Frontend
# normalises on read.
OPTIONS_BY_KEY: dict[str, list] = {
    "CLIPER_LLM_PROVIDER":            _PROVIDER_OPTIONS,
    "CLIPER_PROMPT_REFINER_PROVIDER": _PROVIDER_OPTIONS,
    "CLIPER_TRANSCRIBER":             _TRANSCRIBER_OPTIONS,
    "CLIPER_AGENT_RUNTIME": ["auto", "live", "stub"],
    "CLIPER_FW_DEVICE":     ["auto", "cuda", "cpu"],
    "CLIPER_FW_COMPUTE":    ["auto", "float16", "int8_float16", "int8", "float32"],
    # Whisper model tags — curated dropdowns. Datalist mode keeps free-text
    # fallback so users can pick custom HuggingFace tags.
    "CLIPER_FW_MODEL":      _FW_MODEL_TAGS,
    "CLIPER_VEXA_MODEL":    _VEXA_MODEL_TAGS,
    # Whisper-supported language codes — searchable datalist.
    "CLIPER_FW_LANGUAGE":              _LANGUAGE_OPTIONS,
    "CLIPER_VEXA_LANGUAGE":            _LANGUAGE_OPTIONS,
    "CLIPER_FWHISPER_REMOTE_LANGUAGE": _LANGUAGE_OPTIONS,
    # Beam size — plain enum dropdown, "auto" = let server pick its default.
    "CLIPER_FWHISPER_REMOTE_BEAM_SIZE": _FWHISPER_BEAM_SIZE_OPTIONS,
}

# Keys that should render as a searchable <input list="datalist"> instead of
# a strict <select>. Datalist gives the user filter-as-you-type semantics
# AND keeps free-text fallback for values the catalog doesn't know about
# (rare languages, custom HuggingFace model tags).
_DATALIST_KEYS: frozenset[str] = frozenset({
    "CLIPER_FW_LANGUAGE",
    "CLIPER_VEXA_LANGUAGE",
    "CLIPER_FWHISPER_REMOTE_LANGUAGE",
    "CLIPER_FW_MODEL",
    "CLIPER_VEXA_MODEL",
    "CLIPER_FWHISPER_REMOTE_MODEL",
})

# Cache for /v1/models / /v1/capabilities probes — keyed by base URL so
# changing CLIPER_FWHISPER_REMOTE_BASE_URL invalidates naturally. 5-min TTL
# is plenty for "what models are loaded" since servers rarely swap models
# at runtime.
_FWHISPER_MODEL_CACHE_TTL_S = 300
_fwhisper_model_cache: dict[str, tuple[float, list[str]]] = {}

# Required env keys per transcriber. faster_whisper + vexa carry baked-in
# defaults so they're always "ready"; the others need their managed-API
# credentials. This mirrors what each transcriber actually reads at call
# time in pipeline/transcribers/*.py.
_TRANSCRIBER_REQUIREMENTS: dict[str, list[str]] = {
    "groq":              ["GROQ_API_KEY"],
    "faster_whisper":    [],
    "vexa":              [],
    "fwhisper_remote":   [],   # baked-in DEFAULT_BASE_URL
    "openai_whisper":    ["OPENAI_API_KEY"],
    "openai_gpt4o":      ["OPENAI_API_KEY"],
    "openai_gpt4o_mini": ["OPENAI_API_KEY"],
}

# Per-key relevance: a row is rendered only when the dependency key's
# resolved (or drafted) value is in the listed set. Lets us hide
# transcriber-specific tuning when the user isn't using that transcriber
# — keeps the UI focused instead of asking users to mentally filter
# 8 unrelated knobs.
#
# Shape: { setting_key: { dependency_key: [allowed_values] } }
# Frontend uses dirty drafts when present, falls back to the resolved
# value otherwise — so changing the transcriber dropdown immediately
# reveals/hides the relevant rows before Save lands.
# Human-facing labels + plain-English descriptions for each key. The
# frontend renders `label` as the row's headline and `description` as a
# small caption beneath the input — the env-var name (e.g. ANTHROPIC_API_KEY)
# stays visible as monospace meta so devs can still see what they're
# actually setting. Keep descriptions short (under ~110 chars), focused on
# WHAT this knob controls and WHY a user would touch it.
SETTINGS_META: dict[str, dict[str, str]] = {
    # ── API keys ────────────────────────────────────────────────────────────
    "GROQ_API_KEY": {
        "label": "Groq API key",
        "description": "Powers Groq Whisper transcription (free tier available). Get one at console.groq.com.",
    },
    "GEMINI_API_KEY": {
        "label": "Google Gemini API key",
        "description": "Default LLM for highlight detection. Free tier covers normal use. aistudio.google.com.",
    },
    "OPENAI_API_KEY": {
        "label": "OpenAI API key",
        "description": "Enables openai_whisper / gpt-4o transcription and the openai LLM provider.",
    },
    "ANTHROPIC_API_KEY": {
        "label": "Anthropic API key",
        "description": "Enables the anthropic_api LLM provider (Claude). console.anthropic.com.",
    },
    "OPENROUTER_API_KEY": {
        "label": "OpenRouter API key",
        "description": "One key, hundreds of models — Claude, Llama, DeepSeek, etc. openrouter.ai.",
    },
    "XAI_API_KEY": {
        "label": "xAI (Grok) API key",
        "description": "Enables the xai LLM provider (Grok models). x.ai/api.",
    },
    "DEEPSEEK_API_KEY": {
        "label": "DeepSeek API key",
        "description": "Enables the deepseek LLM provider. Cheap, fast, but excluded from auto-pick.",
    },
    "DASHSCOPE_API_KEY": {
        "label": "Alibaba DashScope key",
        "description": "Alternative to QWEN_API_KEY for Qwen models. Either one works.",
    },
    "QWEN_API_KEY": {
        "label": "Qwen API key",
        "description": "Enables the qwen LLM provider. Either this or DASHSCOPE_API_KEY suffices.",
    },
    "MOONSHOT_API_KEY": {
        "label": "Moonshot (Kimi) key",
        "description": "Alternative to KIMI_API_KEY for Kimi/Moonshot models. Either one works.",
    },
    "KIMI_API_KEY": {
        "label": "Kimi API key",
        "description": "Enables the kimi LLM provider. Either this or MOONSHOT_API_KEY suffices.",
    },
    "MINIMAX_API_KEY": {
        "label": "MiniMax API key",
        "description": "Enables the minimax LLM provider.",
    },
    "PEXELS_API_KEY": {
        "label": "Pexels API key",
        "description": "Lets the agent search Pexels for stock B-roll. Free key at pexels.com/api.",
    },
    # ── Default selection ───────────────────────────────────────────────────
    "CLIPER_LLM_PROVIDER": {
        "label": "Default LLM provider",
        "description": "Which LLM picks highlights and runs the agent. Leave blank to auto-pick from configured keys.",
    },
    "CLIPER_LLM_MODEL": {
        "label": "Default LLM model",
        "description": "Specific model id to use. Leave blank for the provider's recommended default.",
    },
    "CLIPER_AGENT_RUNTIME": {
        "label": "Agent runtime",
        "description": "auto = pick live when an LLM is configured, otherwise stub. Override only for testing.",
    },
    "CLIPER_PROMPT_REFINER_PROVIDER": {
        "label": "Prompt refiner provider",
        "description": "LLM that polishes job prompts before submission. Falls back to the default LLM provider.",
    },
    "CLIPER_PROMPT_REFINER_MODEL": {
        "label": "Prompt refiner model",
        "description": "Model id used by the prompt refiner. Blank = provider default.",
    },
    "CLIPER_TRANSCRIBER": {
        "label": "Transcriber",
        "description": "Speech-to-text engine. faster_whisper runs locally; the others call out to a remote service.",
    },
    # ── Faster Whisper local ────────────────────────────────────────────────
    "CLIPER_FW_MODEL": {
        "label": "Faster Whisper model",
        "description": "Local Whisper model size. tiny.en is fastest; large-v3 is most accurate.",
    },
    "CLIPER_FW_DEVICE": {
        "label": "Faster Whisper device",
        "description": "Where to run the model. auto = CUDA if a GPU is detected, else CPU.",
    },
    "CLIPER_FW_COMPUTE": {
        "label": "Faster Whisper compute type",
        "description": "Numerical precision. int8 is smallest/fastest; float16 is GPU-friendly; float32 is most accurate.",
    },
    "CLIPER_FW_LANGUAGE": {
        "label": "Faster Whisper language",
        "description": "Force a language code (e.g. 'en', 'id'). Blank = autodetect from the audio.",
    },
    # ── Vexa ────────────────────────────────────────────────────────────────
    "CLIPER_VEXA_BASE_URL": {
        "label": "Vexa base URL",
        "description": "URL of your Vexa transcription server. A baked-in default ships with the pipeline.",
    },
    "CLIPER_VEXA_MODEL": {
        "label": "Vexa model",
        "description": "Whisper model variant Vexa should run (e.g. large-v3-turbo).",
    },
    "CLIPER_VEXA_LANGUAGE": {
        "label": "Vexa language",
        "description": "Two-letter language hint passed to Vexa. Blank = autodetect.",
    },
    "CLIPER_VEXA_TIMEOUT": {
        "label": "Vexa timeout (seconds)",
        "description": "How long to wait for a Vexa response before giving up.",
    },
    # ── Remote Faster Whisper ───────────────────────────────────────────────
    "CLIPER_FWHISPER_REMOTE_BASE_URL": {
        "label": "Remote Faster Whisper URL",
        "description": "URL of your self-hosted Faster Whisper API server (POST /v1/transcribe).",
    },
    "CLIPER_FWHISPER_REMOTE_MODEL": {
        "label": "Remote FW model",
        "description": "Whisper model the remote server should use. List is auto-fetched from /v1/models when supported, else falls back to /v1/capabilities.",
    },
    "CLIPER_FWHISPER_REMOTE_LANGUAGE": {
        "label": "Remote FW language",
        "description": "Two-letter language hint. Blank = autodetect.",
    },
    "CLIPER_FWHISPER_REMOTE_BEAM_SIZE": {
        "label": "Remote FW beam size",
        "description": "Decoder beam width. Higher = slower but slightly more accurate.",
    },
    "CLIPER_FWHISPER_REMOTE_TIMEOUT": {
        "label": "Remote FW timeout (seconds)",
        "description": "How long to wait for a transcription response.",
    },
    # ── External hosts ──────────────────────────────────────────────────────
    "CLIPER_OLLAMA_HOST": {
        "label": "Ollama host",
        "description": "URL of your Ollama server (local or remote). Default http://localhost:11434. The model dropdown lists tags pulled on this host.",
    },
    "CLIPER_DASHSCOPE_BASE_URL": {
        "label": "DashScope base URL",
        "description": "Override Alibaba DashScope endpoint (e.g. for an internal proxy).",
    },
    "CLIPER_MINIMAX_BASE_URL": {
        "label": "MiniMax base URL",
        "description": "Override the MiniMax API endpoint.",
    },
    "CLIPER_MOONSHOT_BASE_URL": {
        "label": "Moonshot base URL",
        "description": "Override the Moonshot/Kimi API endpoint.",
    },
    "CLIPER_YTVID_BASE_URL": {
        "label": "YouTube downloader URL",
        "description": "URL of your video-extraction microservice (handles age-gated / region-locked URLs).",
    },
    "CLIPER_YTVID_TIMEOUT": {
        "label": "YouTube downloader timeout",
        "description": "Seconds to wait before falling back to a direct yt-dlp call.",
    },
    # ── Storage / paths (read-only here) ────────────────────────────────────
    "CLIPER_BROLL_DIR": {
        "label": "B-roll directory",
        "description": "Where uploaded B-roll assets live on disk. Restart required to change.",
    },
    "CLIPER_UPLOAD_DIR": {
        "label": "Upload directory",
        "description": "Where source video uploads land. Restart required to change.",
    },
    "CLIPER_SCRFD_MODEL": {
        "label": "SCRFD model path",
        "description": "Path to the local SCRFD ONNX model used for face tracking. Restart required.",
    },
    "CLIPER_CLAUDE_CREDS": {
        "label": "Claude credentials path",
        "description": "Override location of ~/.claude/.credentials.json. Restart required.",
    },
}


# Model-key → provider-key dependencies. The frontend uses this to render
# CLIPER_LLM_MODEL / CLIPER_PROMPT_REFINER_MODEL as a <select> driven by
# whichever provider is currently drafted-or-resolved in the linked
# provider key. The static option list lives in `models_by_provider` on
# the response root (computed per-request so live fetches for
# openai/gemini/openrouter are honored).
MODEL_KEY_LINKS: dict[str, str] = {
    "CLIPER_LLM_MODEL":            "CLIPER_LLM_PROVIDER",
    "CLIPER_PROMPT_REFINER_MODEL": "CLIPER_PROMPT_REFINER_PROVIDER",
}


RELEVANCE_BY_KEY: dict[str, dict[str, list[str]]] = {
    "CLIPER_FW_MODEL":    {"CLIPER_TRANSCRIBER": ["faster_whisper"]},
    "CLIPER_FW_DEVICE":   {"CLIPER_TRANSCRIBER": ["faster_whisper"]},
    "CLIPER_FW_COMPUTE":  {"CLIPER_TRANSCRIBER": ["faster_whisper"]},
    "CLIPER_FW_LANGUAGE": {"CLIPER_TRANSCRIBER": ["faster_whisper"]},
    "CLIPER_VEXA_BASE_URL": {"CLIPER_TRANSCRIBER": ["vexa"]},
    "CLIPER_VEXA_MODEL":    {"CLIPER_TRANSCRIBER": ["vexa"]},
    "CLIPER_VEXA_LANGUAGE": {"CLIPER_TRANSCRIBER": ["vexa"]},
    "CLIPER_VEXA_TIMEOUT":  {"CLIPER_TRANSCRIBER": ["vexa"]},
    "CLIPER_FWHISPER_REMOTE_BASE_URL":  {"CLIPER_TRANSCRIBER": ["fwhisper_remote"]},
    "CLIPER_FWHISPER_REMOTE_MODEL":     {"CLIPER_TRANSCRIBER": ["fwhisper_remote"]},
    "CLIPER_FWHISPER_REMOTE_LANGUAGE":  {"CLIPER_TRANSCRIBER": ["fwhisper_remote"]},
    "CLIPER_FWHISPER_REMOTE_BEAM_SIZE": {"CLIPER_TRANSCRIBER": ["fwhisper_remote"]},
    "CLIPER_FWHISPER_REMOTE_TIMEOUT":   {"CLIPER_TRANSCRIBER": ["fwhisper_remote"]},
    # GROQ_API_KEY stays universal in the transcription section because
    # the Providers section ALSO surfaces it — and groq is the default
    # transcriber. Other transcriber keys live in Providers anyway
    # (OPENAI_API_KEY for openai_whisper / gpt4o variants), so no
    # per-transcriber filtering needed there.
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
    meta = SETTINGS_META.get(key)
    if meta:
        payload["label"] = meta["label"]
        payload["description"] = meta["description"]
    options = _options_for_key(key, settings)
    if options is not None:
        payload["options"] = options
    if key in _DATALIST_KEYS:
        payload["input"] = "datalist"
    return payload


def _options_for_key(key: str, settings) -> list | None:
    """Build the dropdown option list for ``key`` against the current env.

    For provider/transcriber dropdowns we hide options whose required env
    keys aren't set — there's no point offering "openai" if OPENAI_API_KEY
    is blank. The currently-resolved value, if any, is always preserved
    in the list (annotated when its requirements are missing) so the user
    can still SEE what's currently selected even when it's broken.

    Plain enum keys (CLIPER_FW_DEVICE etc.) get their static option list
    unchanged.
    """
    if key == "CLIPER_FWHISPER_REMOTE_MODEL":
        # Dynamic — probe the configured server's /v1/models or
        # /v1/capabilities endpoint. Empty list signals the frontend to
        # render a free-text datalist (no suggestions, but user can type
        # any model name they want).
        return _fetch_fwhisper_remote_models(settings)

    if key not in OPTIONS_BY_KEY:
        return None

    base = OPTIONS_BY_KEY[key]
    if key in {"CLIPER_LLM_PROVIDER", "CLIPER_PROMPT_REFINER_PROVIDER"}:
        return _filter_provider_options(base, settings, current=getattr(settings, key, None))
    if key == "CLIPER_TRANSCRIBER":
        return _filter_transcriber_options(base, settings, current=getattr(settings, key, None))
    return list(base)


def _fetch_fwhisper_remote_models(settings) -> list[str]:
    """Ask the configured fwhisper_remote server which models it can serve.

    Two server flavors in the wild:
      1. OpenAI-compatible (e.g. Speaches, faster-whisper-server) — exposes
         GET /v1/models returning ``{"data": [{"id": "...", ...}, ...]}``.
         Returns the full list.
      2. Single-model FastAPI shim (e.g. ``148.251.2.227:9001``) —
         exposes GET /v1/capabilities returning ``{"model": "<name>", ...}``.
         Server has loaded ONE model; we surface it as a one-item list so
         the user can see what they're talking to.

    Cached per base URL for 5 min so repeated /settings GETs don't hammer
    the server. Network errors / unsupported endpoints fall through to
    an empty list — the datalist input still works as plain free-text.
    """
    from .agent import _fetch_json  # reuse the same urllib-backed helper
    from pipeline.transcribers.fwhisper_remote import DEFAULT_BASE_URL

    base = (getattr(settings, "CLIPER_FWHISPER_REMOTE_BASE_URL", None) or DEFAULT_BASE_URL).strip().rstrip("/")
    if not base:
        return []

    now = time.monotonic()
    cached = _fwhisper_model_cache.get(base)
    if cached and now - cached[0] < _FWHISPER_MODEL_CACHE_TTL_S:
        return list(cached[1])

    models: list[str] = []

    # Try /v1/models first — OpenAI-compatible servers.
    try:
        payload = _fetch_json(f"{base}/v1/models", {})
        items = payload.get("data") or []
        ids = sorted({
            str(item.get("id") or "").strip()
            for item in items
            if isinstance(item, dict) and item.get("id")
        })
        if ids:
            models = ids
    except Exception:
        pass

    # Fall back to /v1/capabilities — single-model servers.
    if not models:
        try:
            payload = _fetch_json(f"{base}/v1/capabilities", {})
            single = str(payload.get("model") or "").strip()
            if single:
                models = [single]
        except Exception:
            pass

    _fwhisper_model_cache[base] = (now, models)
    return list(models)


def _filter_provider_options(
    base: list[dict[str, str]], settings, current: str | None
) -> list[dict[str, str]]:
    """Return the subset of provider options the user can actually pick."""
    current_val = (current or "").strip()
    ollama_kind = _resolve_ollama_kind(settings)
    out: list[dict[str, str]] = []
    for opt in base:
        provider = opt["value"]
        configured = _provider_configured(provider, settings)
        if not configured and provider != current_val:
            continue
        entry = dict(opt)
        # Ollama's local-vs-external classification depends on where the
        # user pointed CLIPER_OLLAMA_HOST. A localhost (default) target
        # keeps audio/prompts on this machine; a remote host (the user's
        # 38.65.170.189 box, etc.) sends them across the network. Mislabeling
        # this as always-local would lie about the trust boundary.
        if provider == "ollama":
            entry["kind"] = ollama_kind
        if not configured:
            entry["unconfigured"] = "1"
        out.append(entry)
    return out


def _resolve_ollama_kind(settings) -> str:
    """Decide whether the configured Ollama host counts as local or external.

    Local = loopback (localhost / 127.x / ::1) or unset (defaults to
    http://localhost:11434). Anything else is a remote host so the option
    should render under "External" — audio + prompts leave the box.
    """
    raw = (getattr(settings, "CLIPER_OLLAMA_HOST", None) or "").strip()
    if not raw:
        return "local"
    try:
        from urllib.parse import urlparse
        host = (urlparse(raw).hostname or raw).lower()
    except Exception:
        host = raw.lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        return "local"
    if host.startswith("127."):
        return "local"
    return "external"


def _filter_transcriber_options(
    base: list[dict[str, str]], settings, current: str | None
) -> list[dict[str, str]]:
    """Return the subset of transcriber options whose required keys are set."""
    current_val = (current or "").strip()
    out: list[dict[str, str]] = []
    for opt in base:
        name = opt["value"]
        required = _TRANSCRIBER_REQUIREMENTS.get(name, [])
        configured = all(_has_resolved_value(settings, k) for k in required)
        if not configured and name != current_val:
            continue
        entry = dict(opt)
        if not configured:
            entry["unconfigured"] = "1"
        out.append(entry)
    return out


def _models_by_provider() -> dict[str, list[str]]:
    """Curated `{provider: [model_id, ...]}` map for the model dropdowns.

    Lazily-imports the agent route so this module stays loadable even if
    the agent runtime fails to initialise; on failure, returns an empty
    map and the frontend falls back to plain free-text input.
    """
    try:
        from .agent import provider_models_map
        return provider_models_map()
    except Exception:
        return {}


def _provider_configured(provider: str, settings) -> bool:
    """Whether ``provider`` has the credentials it needs in this env.

    Mirrors :func:`pipeline.llm_providers.is_provider_configured` but reads
    through the layered Settings (env > .env.local > .env) so .env entries
    register without us having to also push them into ``os.environ``.
    """
    if provider == "ollama":
        return True
    if provider == "claude_oauth":
        from pipeline._claude_oauth_auth import is_available as _claude_logged_in
        return bool(_claude_logged_in())
    from pipeline.llm_providers import _API_KEY_PROVIDER_ENVS  # type: ignore[attr-defined]
    for known, env_names in _API_KEY_PROVIDER_ENVS:
        if known == provider:
            return any(_has_resolved_value(settings, n) for n in env_names)
    # Unknown provider — assume configured so registry-only entries don't
    # silently disappear.
    return True


def _has_resolved_value(settings, key: str) -> bool:
    """True iff Settings() resolves this key to a non-empty value.

    Uses the Settings instance (env > .env.local > .env) instead of raw
    os.environ so readiness stays consistent with the GET set:true field.
    A user who cleared an override in .env.local but still has the key
    in .env sees set:true AND ready:true — the actual runtime client
    code path is also re-resolved through Settings.
    """
    raw = getattr(settings, key, None)
    return bool(raw and str(raw).strip())


def _resolve_health() -> dict[str, Any]:
    """Compute readiness for the LLM provider and the transcriber.

    Both fields resolve to ``{selected, ready, missing}``:
      - selected: the provider/transcriber name that WOULD run today
        (auto-pick fallback applied for LLM, env-or-default for transcriber)
      - ready:   true when every required env key is set
      - missing: list of env keys the user still needs to populate

    "Ready" doesn't guarantee the provider responds — only that we have
    the credentials to try. A network failure or rate-limit is a
    separate runtime concern surfaced at call time.
    """
    settings = get_settings()

    # ── LLM provider ─────────────────────────────────────────────────────────
    explicit_llm = (settings.CLIPER_LLM_PROVIDER or "").strip()
    selected_llm = explicit_llm or _auto_pick_llm(settings)
    llm_missing = _missing_keys_for_llm(selected_llm, settings)
    llm_ready = not llm_missing

    # ── Transcriber ──────────────────────────────────────────────────────────
    selected_tx = (settings.CLIPER_TRANSCRIBER or "").strip() or "groq"
    tx_required = _TRANSCRIBER_REQUIREMENTS.get(selected_tx, [])
    tx_missing = [k for k in tx_required if not _has_resolved_value(settings, k)]
    tx_ready = not tx_missing

    return {
        "llm_provider": {
            "selected": selected_llm,
            "ready":    llm_ready,
            "missing":  llm_missing,
            "explicit": bool(explicit_llm),
        },
        "transcriber": {
            "selected": selected_tx,
            "ready":    tx_ready,
            "missing":  tx_missing,
            "explicit": bool(settings.CLIPER_TRANSCRIBER),
        },
    }


def _auto_pick_llm(settings) -> str:
    """Pick the LLM provider when CLIPER_LLM_PROVIDER is unset.

    Mirrors pipeline.llm_providers.default_provider_name's priority chain
    but reads through the Settings instance so .env values are honored
    without depending on os.environ being primed at PATCH time.

    Order: claude_oauth (subscription beats per-token billing) → first
    configured API-key provider → gemini fallback.
    """
    # Claude Code OAuth wins first when the user is logged in — their
    # Pro/Max subscription is cheaper than burning API-key tokens on the
    # same model, and they explicitly authenticated on this machine.
    from pipeline._claude_oauth_auth import is_available as _claude_logged_in
    if _claude_logged_in():
        return "claude_oauth"

    from pipeline.llm_providers import _API_KEY_PROVIDER_ENVS, _AUTO_PICK_EXCLUDE  # type: ignore[attr-defined]
    for provider, env_names in _API_KEY_PROVIDER_ENVS:
        if provider in _AUTO_PICK_EXCLUDE:
            continue
        if any(_has_resolved_value(settings, name) for name in env_names):
            return provider

    return "gemini"


def _missing_keys_for_llm(provider: str, settings) -> list[str]:
    """Map a provider name to the env key(s) it needs but doesn't have set.

    Mirrors pipeline.llm_providers._API_KEY_PROVIDER_ENVS so callers can
    show the exact key names to fix. claude_oauth + ollama are special-cased
    because they don't use ANTHROPIC/OPENAI-style env vars.
    """
    from pipeline.llm_providers import _API_KEY_PROVIDER_ENVS  # type: ignore[attr-defined]
    if provider == "claude_oauth":
        from pipeline._claude_oauth_auth import is_available as _claude_logged_in
        if _claude_logged_in():
            return []
        return ["CLIPER_CLAUDE_CREDS (run `claude` to log in)"]
    if provider == "ollama":
        return []  # local server; readiness checked by hitting the host
    for known, env_names in _API_KEY_PROVIDER_ENVS:
        if known == provider:
            missing = [n for n in env_names if not _has_resolved_value(settings, n)]
            # When ANY of the alias names is set, treat as configured
            # (qwen accepts DASHSCOPE_API_KEY OR QWEN_API_KEY, etc.).
            if len(missing) < len(env_names):
                return []
            return missing
    return []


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
        "health": {llm_provider: {...}, transcriber: {...}},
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
        "health":   _resolve_health(),
        "allowed_patch_keys": sorted(ALLOWED_PATCH_KEYS),
        "relevance": RELEVANCE_BY_KEY,
        "model_key_links":    MODEL_KEY_LINKS,
        "models_by_provider": _models_by_provider(),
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
