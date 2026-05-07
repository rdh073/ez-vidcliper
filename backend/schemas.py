"""Pydantic request/response models for the FastAPI backend."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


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
    "openai":        {"web_search", "web_fetch"},
    "gemini":        {"web_search", "web_fetch"},
    "xai":           {"web_search"},
    # claude_oauth uses our hand-rolled httpx streamer (not pydantic-ai's
    # provider classes), so its built-in tool path is implemented separately
    # — currently empty until that path lands.
    "claude_oauth":  set(),
}


def builtin_tools_supported(provider: str) -> set[BuiltinToolName]:
    """Return the set of built-in tools supported by ``provider``."""
    return BUILTIN_TOOL_PROVIDER_SUPPORT.get(provider, set())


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
    # ones that don't (deepseek, ollama, claude_oauth, etc.). Frontend uses
    # this to enable/disable per-provider toggles instead of duplicating the
    # support matrix client-side.
    builtin_tools_supported: list[BuiltinToolName] = Field(default_factory=list)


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
    allow_tools: bool = Field(
        False,
        description="Whether this turn may execute dashboard tools. Plain chat should leave this false.",
    )
