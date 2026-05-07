"""Pydantic request/response models for the FastAPI backend."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


# ── Jobs ───────────────────────────────────────────────────────────────────────

class CreateJobRequest(BaseModel):
    source: str = Field(..., min_length=1, description="YouTube URL or local video path")
    num_clips: int = Field(5, ge=1, le=20)
    min_dur: int = Field(30, ge=5, le=600)
    max_dur: int = Field(90, ge=5, le=900)
    reframe: Literal["face", "blur", "center", "split", "multi", "none"] = "face"
    aspect_ratio: Literal["9:16", "1:1", "16:9"] = Field(
        "9:16",
        description="Output aspect ratio. 9:16 vertical (default), 1:1 square, 16:9 horizontal.",
    )
    tracker: Literal["auto", "mediapipe", "haar", "scrfd"] = "auto"
    karaoke: bool = True
    hook_overlay: bool = True
    user_prompt: str | None = Field(
        None,
        max_length=1000,
        description="Optional natural-language guidance for highlight selection",
    )
    template_id: int | None = Field(
        None,
        description="Optional brand_templates.id to apply caption styling",
    )
    transcriber: Literal[
        "groq", "faster_whisper", "vexa",
        "fwhisper_remote",
        "openai_whisper", "openai_gpt4o", "openai_gpt4o_mini",
    ] | None = Field(
        None,
        description="Transcription provider. None = use CLIPER_TRANSCRIBER env or default 'groq'.",
    )
    llm_provider: Literal[
        "claude_oauth", "anthropic_api", "gemini", "openai", "openrouter",
        "ollama", "deepseek", "qwen", "kimi", "xai", "minimax",
    ] | None = Field(
        None,
        description="LLM provider for highlight scoring. None = use CLIPER_LLM_PROVIDER env or auto-pick.",
    )
    llm_model: str | None = Field(
        None,
        max_length=120,
        description="Model override, e.g. 'gpt-4o-mini', 'anthropic/claude-haiku-4.5', 'llama3.1:8b'.",
    )
    output_dir: str | None = None
    temp_dir: str | None = None


class CreateJobResponse(BaseModel):
    job_id: str
    status: str
    status_url: str
    events_url: str


# ── Clips ──────────────────────────────────────────────────────────────────────

class ClipPatchRequest(BaseModel):
    title: str | None = Field(None, max_length=200)
    hook: str | None = Field(None, max_length=200)
    reason: str | None = Field(None, max_length=2000)
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, ge=0)
    virality_score: int | None = Field(None, ge=0, le=100)


class ClipReactionRequest(BaseModel):
    liked: bool | None  # True / False / null clears


# ── Brand templates ────────────────────────────────────────────────────────────

class _TemplateFields(BaseModel):
    """Shared template field definitions for create/patch (DRY)."""
    caption_font_name: str | None = Field(None, max_length=80)
    caption_font_size_pct: float | None = Field(None, gt=0, lt=0.5)
    caption_primary_color: str | None = Field(None, max_length=20)
    caption_secondary_color: str | None = Field(None, max_length=20)
    caption_outline_color: str | None = Field(None, max_length=20)
    caption_outline_width: int | None = Field(None, ge=0, le=20)
    caption_shadow_color: str | None = Field(None, max_length=20)
    caption_margin_v_pct: float | None = Field(None, ge=0, lt=1)
    hook_font_size_pct: float | None = Field(None, gt=0, lt=0.5)
    hook_box_alpha: float | None = Field(None, ge=0, le=1)
    # Phase 4 — logo / CTA / intro / outro. Empty string ("") means "off".
    logo_path: str | None = Field(None, max_length=500)
    logo_position: Literal[
        "top-left", "top-right", "bottom-left", "bottom-right"
    ] | None = None
    logo_scale_pct: float | None = Field(
        None, gt=0, lt=0.5,
        description="Logo width as fraction of output width (e.g. 0.08 = 8%).",
    )
    logo_opacity: float | None = Field(None, ge=0, le=1)
    cta_text: str | None = Field(None, max_length=120)
    cta_duration_s: float | None = Field(
        None, ge=0, le=15,
        description="Seconds at the end of the clip the CTA stays on screen.",
    )
    intro_path: str | None = Field(None, max_length=500)
    outro_path: str | None = Field(None, max_length=500)


class BrandTemplateRequest(_TemplateFields):
    name: str = Field(..., min_length=1, max_length=80)


class BrandTemplatePatch(_TemplateFields):
    name: str | None = Field(None, min_length=1, max_length=80)


# ── B-roll assets (Phase 7) ───────────────────────────────────────────────────

class BrollAssetRegister(BaseModel):
    """Register a B-roll asset by URL or local path. For multipart upload use
    the dedicated POST /broll/upload endpoint."""
    name: str = Field(..., min_length=1, max_length=120)
    source_type: Literal["upload", "url", "pexels"] = "url"
    source_path: str | None = Field(None, max_length=500)
    source_url: str | None = Field(None, max_length=500)
    duration: float | None = Field(None, ge=0)
    width: int | None = Field(None, ge=0)
    height: int | None = Field(None, ge=0)
    keywords: str | None = Field(None, max_length=500)


class PexelsSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=120)
    per_page: int = Field(8, ge=1, le=24)
    orientation: Literal["portrait", "landscape", "square"] | None = None


# ── Helpers ────────────────────────────────────────────────────────────────────

def model_to_dict(model: BaseModel) -> dict[str, object]:
    """Pydantic v2 first, fall back to v1."""
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


# ── Agent assistant ────────────────────────────────────────────────────────────

# Provider-side built-in tools the user can opt into per session. These run on
# the provider's infrastructure (billed by them, not us) — they're distinct
# from our custom tool registry. Support varies by provider; the map below is
# the single source of truth and is also imported by the runtime + the route
# validator. See pydantic-ai docs/builtin-tools.md for the canonical matrix.
BuiltinToolName = Literal["web_search", "web_fetch"]

BUILTIN_TOOL_PROVIDER_SUPPORT: dict[str, set[BuiltinToolName]] = {
    "anthropic_api": {"web_search", "web_fetch"},
    "claude_oauth":  {"web_search", "web_fetch"},
    "openai":        {"web_search", "web_fetch"},
    "gemini":        {"web_search", "web_fetch"},
    "xai":           {"web_search"},
}


def builtin_tools_supported(provider: str) -> set[BuiltinToolName]:
    """Return the set of built-in tools supported by ``provider``."""
    return BUILTIN_TOOL_PROVIDER_SUPPORT.get(provider, set())


# Multimodal attachment kinds the user can send alongside a chat turn. These
# map to pydantic-ai's ImageUrl / AudioUrl / VideoUrl / DocumentUrl (and
# BinaryContent for inline bytes). The map below is the single source of
# truth for which provider can render which kind; route + frontend both
# read it. Provider docs:
#   https://ai.pydantic.dev/input/
#   https://ai.pydantic.dev/models/google/  (YouTube URL passthrough)
AttachmentKind = Literal["image", "audio", "video", "document"]
ContextAttachmentKind = Literal["job", "clip", "broll", "brand"]

MULTIMODAL_PROVIDER_SUPPORT: dict[str, set[AttachmentKind]] = {
    # Anthropic (both API key + Claude Code OAuth) — image + PDF.
    "anthropic_api": {"image", "document"},
    "claude_oauth":  {"image", "document"},
    # OpenAI — image + audio (gpt-4o*) + document (PDF via Responses API).
    "openai":        {"image", "audio", "document"},
    # Gemini — full multimodal incl. YouTube URL passthrough on VideoUrl.
    "gemini":        {"image", "audio", "video", "document"},
    # xAI — image only on grok-vision.
    "xai":           {"image"},
}


def multimodal_supported(provider: str) -> set[AttachmentKind]:
    """Return the set of attachment kinds supported by ``provider``."""
    return MULTIMODAL_PROVIDER_SUPPORT.get(provider, set())


class Attachment(BaseModel):
    """One file attached to a chat turn.

    Either ``url`` (remote, model fetches itself) or ``data_base64`` + a
    declared ``media_type`` (inline bytes, we forward as BinaryContent).
    Exactly one source field must be set; ``model_validator`` enforces it.

    ``filename`` is cosmetic — surfaced in tool histories and UI but not
    consulted by the model. ``kind`` is the user's declaration of how the
    model should interpret the bytes; we don't try to sniff media types
    from URLs because providers do that themselves.
    """
    kind: AttachmentKind = Field(..., description="image / audio / video / document")
    url: str | None = Field(
        None, max_length=4000,
        description="Remote URL the provider fetches itself (preferred for large files / YouTube).",
    )
    data_base64: str | None = Field(
        None, max_length=20_000_000,  # ~14 MB raw after decode
        description="Base64-encoded inline bytes. Forwarded as BinaryContent.",
    )
    media_type: str | None = Field(
        None, max_length=120,
        description="MIME type (e.g. image/png, application/pdf). Required when data_base64 is set.",
    )
    filename: str | None = Field(None, max_length=240)

    @model_validator(mode="after")
    def _exactly_one_source(self) -> "Attachment":
        has_url = bool((self.url or "").strip())
        has_data = bool((self.data_base64 or "").strip())
        if has_url == has_data:  # both or neither
            raise ValueError("attachment requires exactly one of url / data_base64")
        if has_data and not (self.media_type or "").strip():
            raise ValueError("attachment with data_base64 must declare media_type")
        return self


class ContextAttachment(BaseModel):
    """Structured dashboard context attached to a chat turn.

    Unlike multimodal attachments, these are provider-agnostic text snapshots
    from the local inspector. The route folds them into the user prompt so
    every model can reason over the same job/clip/B-roll/brand context.
    """
    kind: ContextAttachmentKind = Field(..., description="job / clip / broll / brand")
    title: str = Field(..., min_length=1, max_length=160)
    text: str = Field(..., min_length=1, max_length=8000)
    source_id: str | None = Field(None, max_length=160)


class CreateAgentSessionRequest(BaseModel):
    job_id: str | None = Field(None, description="Optional job to bind for context")
    provider: str | None = Field(None, max_length=40, description="LLM provider. None = env default or auto-pick.")
    model: str | None = Field(None, max_length=120, description="Model id. None = provider default.")
    title: str | None = Field(None, max_length=120)
    builtin_tools: list[BuiltinToolName] | None = Field(
        None,
        max_length=8,
        description=(
            "Provider-side built-in tools to enable on this session "
            "(web_search, web_fetch). Validated against the chosen "
            "provider's support set; mismatch returns 422. Costs are "
            "billed by the provider, not by VidCliper."
        ),
    )


class AgentProviderSpec(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    label: str = Field(..., min_length=1, max_length=80)
    default_model: str = Field("", max_length=120)
    models: list[str] = Field(default_factory=list)
    # Provider-side built-in tools this provider supports — empty for the
    # ones that don't (deepseek, ollama, openrouter, etc.). Frontend uses
    # this to enable/disable per-provider toggles instead of duplicating the
    # support matrix client-side.
    builtin_tools_supported: list[BuiltinToolName] = Field(default_factory=list)
    # Multimodal attachment kinds (image / audio / video / document) this
    # provider can ingest. Same client-side use case: gate the composer's
    # attachment picker per provider so users don't try to send a video to
    # a text-only model.
    multimodal_support: list[AttachmentKind] = Field(default_factory=list)


class AgentProviderCatalogResponse(BaseModel):
    default_provider: str = Field(..., min_length=1, max_length=40)
    default_model: str = Field("", max_length=120)
    providers: list[AgentProviderSpec]


class AgentPromptRefineRequest(BaseModel):
    draft: str = Field(..., min_length=1, max_length=4000)
    audience: str | None = Field(None, max_length=240)
    vibe: str | None = Field(None, max_length=240)
    language: str = Field("en", min_length=1, max_length=40)


class AgentPromptRefineResponse(BaseModel):
    refined: str = Field(..., min_length=1)
    bullets: list[str] = Field(default_factory=list)
    reasoning: str = ""


class AgentMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)
    display_text: str | None = Field(
        None,
        min_length=1,
        max_length=8000,
        description=(
            "Optional user-visible text for command shortcuts. The runtime "
            "uses `text`; the transcript shows `display_text` when present."
        ),
    )
    allow_tools: bool = Field(
        False,
        description="Whether this turn may execute dashboard tools. Plain chat should leave this false.",
    )
    attachments: list[Attachment] | None = Field(
        None,
        max_length=8,
        description=(
            "Optional multimodal attachments for this turn (image / audio / "
            "video / document). Validated against the session's provider; "
            "mismatch returns 422."
        ),
    )
    context_attachments: list[ContextAttachment] | None = Field(
        None,
        max_length=8,
        description=(
            "Optional provider-agnostic inspector context snapshots attached "
            "to this turn (job / clip / broll / brand)."
        ),
    )


class AgentDeferredToolDecisionRequest(BaseModel):
    action: Literal["approve", "deny"] = Field(
        ...,
        description="Approve or deny one pending deferred tool call.",
    )
    message: str | None = Field(
        None,
        max_length=1000,
        description="Optional denial reason shown to the model and transcript.",
    )
