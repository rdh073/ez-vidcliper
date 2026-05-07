"""Agent assistant routes — create session, send message, stream events.

The route handlers stay thin: they own the SSE plumbing and delegate the
LLM/tool work to :mod:`backend.agent.runtime`. Session + message persistence
goes through :class:`JobStore`.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
import urllib.request
from dataclasses import asdict, is_dataclass
from typing import AsyncIterable
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from ..agent import build_tool_specs, get_runtime
from ..agent.runtime import AgentEvent, AgentRunDeps
from ..schemas import (
    AgentMessageRequest,
    AgentPromptRefineRequest,
    AgentPromptRefineResponse,
    AgentProviderCatalogResponse,
    AgentProviderSpec,
    Attachment,
    CreateAgentSessionRequest,
    builtin_tools_supported,
    model_to_dict,
    multimodal_supported,
)
from ..store_singleton import get_store


router = APIRouter(tags=["agent"], prefix="/agent")


# ── session lifecycle ──────────────────────────────────────────────────────────

@router.post("/sessions", status_code=201)
def create_session(payload: CreateAgentSessionRequest) -> dict[str, object]:
    fields = model_to_dict(payload)

    store = get_store()
    session_id = uuid4().hex
    provider = fields.get("provider") or _default_provider()
    model = fields.get("model") or _default_model(str(provider))

    # Validate any opted-in built-in tools against the provider's support set.
    # Reject the whole request with 422 on mismatch — a 200 with silent drop
    # would leave the user wondering why their toggle didn't fire.
    requested_builtin = list(fields.get("builtin_tools") or [])
    if requested_builtin:
        supported = builtin_tools_supported(str(provider))
        unsupported = [t for t in requested_builtin if t not in supported]
        if unsupported:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"provider {provider!r} does not support built-in tool(s) "
                    f"{unsupported}. Supported on this provider: "
                    f"{sorted(supported) or '(none)'}."
                ),
            )

    return _serialize_session(store.create_agent_session(
        session_id,
        provider=str(provider),
        model=str(model),
        job_id=fields.get("job_id"),
        title=str(fields.get("title") or ""),
        builtin_tools=requested_builtin,
    ))


@router.get("/sessions/{session_id}")
def get_session(session_id: str) -> dict[str, object]:
    store = get_store()
    s = store.get_agent_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail="session not found")
    return {
        "session": _serialize_session(s),
        "messages": [_serialize_message(m) for m in store.get_agent_messages(session_id)],
    }


@router.get("/sessions")
def list_sessions(limit: int = 50) -> dict[str, object]:
    store = get_store()
    return {"sessions": [_serialize_session(s) for s in store.list_agent_sessions(limit=limit)]}


@router.get("/providers", response_model=AgentProviderCatalogResponse)
def list_providers() -> AgentProviderCatalogResponse:
    default_provider = _default_provider()
    return AgentProviderCatalogResponse(
        default_provider=default_provider,
        default_model=_default_model(default_provider),
        providers=_provider_catalog(),
    )


# ── prompt refinement ─────────────────────────────────────────────────────────

@router.post("/refine-prompt", response_model=AgentPromptRefineResponse)
def refine_prompt(payload: AgentPromptRefineRequest) -> AgentPromptRefineResponse:
    result = _call_tool("refine_user_prompt", model_to_dict(payload))
    error = result.get("error")
    if error:
        detail = str(error)
        status = 400 if "draft is empty" in detail else 502
        raise HTTPException(status_code=status, detail=detail)
    return AgentPromptRefineResponse(**result)


# ── send a turn ────────────────────────────────────────────────────────────────

@router.post("/sessions/{session_id}/messages", status_code=202)
def send_message(session_id: str, payload: AgentMessageRequest) -> dict[str, object]:
    store = get_store()
    session = store.get_agent_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session not found")

    # Validate attachments against the session's provider before we write
    # anything. A mismatch (e.g. video on anthropic) is the user's mistake;
    # surface a clear 422 instead of letting the runtime fail mid-stream.
    attachments = payload.attachments or []
    if attachments:
        provider = str(session.get("provider") or "")
        supported = multimodal_supported(provider)
        unsupported = sorted({a.kind for a in attachments} - supported)
        if unsupported:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"provider {provider!r} doesn't support attachment "
                    f"kind(s): {', '.join(unsupported)}. "
                    f"Supported: {sorted(supported) or 'none'}."
                ),
            )

    content: dict[str, object] = {
        "text": payload.text,
        "allow_tools": payload.allow_tools,
    }
    if payload.display_text:
        content["display_text"] = payload.display_text
    if attachments:
        content["attachments"] = [a.model_dump(exclude_none=True) for a in attachments]

    msg = store.append_agent_message(session_id, role="user", content=content)
    return {"message_id": msg["id"], "status": "queued"}


# ── stream events ──────────────────────────────────────────────────────────────

# Single-stream-per-session registry. Each session_id maps to an
# asyncio.Event that signals the active stream to terminate. When a new SSE
# client connects to a session that already has a live stream, we set the
# old event so the prior stream's loop bails out before the new one starts.
# Single-tenant local app — no need for cross-process locking.
_active_streams: dict[str, asyncio.Event] = {}


@router.get("/sessions/{session_id}/stream", response_class=EventSourceResponse)
async def stream_session(
    session_id: str, request: Request,
) -> AsyncIterable[ServerSentEvent]:
    """Stream agent events as SSE.

    EventSourceResponse handles keep-alive pings, Cache-Control, and
    X-Accel-Buffering automatically — no manual heartbeats or headers needed.
    The loop polls the message store every second to discover new user turns.

    Lifecycle:
      - Bails out the moment the HTTP client disconnects.
      - At most one stream per session_id; a newer connection evicts the
        older to prevent duplicate LLM calls when the user has the dashboard
        open in two tabs.
    """
    store = get_store()
    if store.get_agent_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session not found")

    # Evict any prior stream on this session, then register ourselves.
    prior = _active_streams.get(session_id)
    if prior is not None:
        prior.set()
    cancel = asyncio.Event()
    _active_streams[session_id] = cancel

    try:
        async for event in _stream_session_loop(store, session_id, request, cancel):
            yield event
    finally:
        # Only deregister if we're still the registered stream — a newer
        # connection may have replaced us mid-flight.
        if _active_streams.get(session_id) is cancel:
            _active_streams.pop(session_id, None)


async def _stream_session_loop(
    store, session_id: str, request: Request, cancel: asyncio.Event,
) -> AsyncIterable[ServerSentEvent]:
    while True:
        if cancel.is_set() or await request.is_disconnected():
            return

        session = store.get_agent_session(session_id)
        if session is None:
            yield ServerSentEvent(data={"type": "error", "error": "session deleted"})
            return

        # A user message is pending until an assistant response is persisted
        # after it. This makes SSE reconnects idempotent.
        messages = store.get_agent_messages(session_id)
        last_assistant_id = max(
            (m["id"] for m in messages if m["role"] == "assistant"),
            default=0,
        )
        pending = next(
            (m for m in messages
             if m["id"] > last_assistant_id and m["role"] == "user"),
            None,
        )
        if pending is None:
            # Idle — sleep and re-poll. EventSourceResponse sends its own
            # keep-alive ping every 15s; we don't need to yield anything.
            await asyncio.sleep(1.0)
            continue

        user_content = pending.get("content") or {}
        user_text = user_content.get("text", "")
        user_attachments = user_content.get("attachments") or []

        history = [
            {"role": m["role"], "content": m.get("content")}
            for m in messages if m["id"] < pending["id"]
        ]

        runtime = get_runtime()

        # Per-turn deps drive tool visibility inside the runtime — the route
        # always hands over the full registry; the runtime's _filter_visible
        # applies allow_tools + per-tool visible_when uniformly across both
        # provider paths. Disclosure-only questions ("what tools do you have")
        # answered by the model still see the full registry described in the
        # system prompt; only EXECUTION is gated by allow_tools.
        allow_tools = bool((pending.get("content") or {}).get("allow_tools"))
        tool_registry = build_tool_specs(store)
        run_deps = AgentRunDeps(
            allow_tools=allow_tools,
            job_id=session.get("job_id"),
            builtin_tools=tuple(session.get("builtin_tools") or ()),
        )

        # Buffer the assistant turn so we can persist it once the stream completes
        buffered_text = ""
        tokens_in = tokens_out = 0
        cost_total = 0.0
        tool_record: list[dict] = []

        try:
            async for event in runtime.stream(
                user_text=user_text,
                history=history,
                provider=str(session.get("provider") or "gemini"),
                model=str(session.get("model") or ""),
                tools=tool_registry,
                deps=run_deps,
                attachments=user_attachments,
            ):
                payload = _event_payload(event)
                if payload.get("type") == "token":
                    buffered_text += payload.get("text", "")
                elif payload.get("type") == "tool_call":
                    tool_record.append({"call": payload.get("toolCall")})
                elif payload.get("type") == "tool_result":
                    tool_record.append({"result": {
                        "tool_call_id": payload.get("toolCallId"),
                        "result_json": payload.get("resultJson"),
                        "latency_ms": payload.get("latencyMs"),
                        "cost_usd": payload.get("costUsd"),
                    }})
                elif payload.get("type") == "tokens_used":
                    tokens_in += int(payload.get("in", 0))
                    tokens_out += int(payload.get("out", 0))
                    cost_total += float(payload.get("costUsd", 0.0))

                yield ServerSentEvent(data=payload)
        except Exception as exc:  # noqa: BLE001
            yield ServerSentEvent(data={"type": "error", "error": str(exc)})

        # Persist the completed assistant turn
        store.append_agent_message(
            session_id,
            role="assistant",
            content={"text": buffered_text, "tool_record": tool_record},
            tokens_in=tokens_in or None,
            tokens_out=tokens_out or None,
            cost_usd=cost_total or None,
        )


# ── helpers ────────────────────────────────────────────────────────────────────

_PROVIDER_CATALOG = [
    AgentProviderSpec(
        id="claude_oauth",
        label="Claude (Pro/Max)",
        default_model="claude-sonnet-4-6",
        models=["claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-7"],
    ),
    AgentProviderSpec(
        id="anthropic_api",
        label="Claude (API key)",
        default_model="claude-haiku-4-5",
        models=["claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-7"],
    ),
    AgentProviderSpec(
        id="gemini",
        label="Gemini",
        default_model="gemini-2.5-flash-lite",
        models=["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"],
    ),
    AgentProviderSpec(
        id="openai",
        label="OpenAI",
        default_model="gpt-4o-mini",
        models=["gpt-4o-mini", "gpt-4o", "gpt-5"],
    ),
    AgentProviderSpec(
        id="openrouter",
        label="OpenRouter",
        default_model="google/gemini-2.5-flash-lite",
        models=[
            "google/gemini-2.5-flash-lite",
            "anthropic/claude-haiku-4.5",
            "deepseek/deepseek-chat",
            "x-ai/grok-3",
        ],
    ),
    AgentProviderSpec(
        id="deepseek",
        label="DeepSeek",
        default_model="deepseek-chat",
        models=["deepseek-chat", "deepseek-reasoner"],
    ),
    AgentProviderSpec(
        id="qwen",
        label="Qwen",
        default_model="qwen-plus",
        models=["qwen-plus", "qwen-max", "qwen-flash"],
    ),
    AgentProviderSpec(
        id="kimi",
        label="Kimi",
        default_model="kimi-k2-0905-preview",
        models=["kimi-k2-0905-preview", "moonshot-v1-128k"],
    ),
    AgentProviderSpec(
        id="xai",
        label="xAI Grok",
        default_model="grok-3-mini",
        models=["grok-3-mini", "grok-3", "grok-4-latest"],
    ),
    AgentProviderSpec(
        id="minimax",
        label="MiniMax",
        default_model="MiniMax-M2",
        models=["MiniMax-M2"],
    ),
    AgentProviderSpec(
        id="ollama",
        label="Ollama (local)",
        default_model="llama3.1:8b",
        models=["llama3.1:8b", "llama3.3:70b-instruct", "qwen2.5:7b", "deepseek-r1:8b"],
    ),
]

_PROVIDER_DEFAULT_MODELS = {spec.id: spec.default_model for spec in _PROVIDER_CATALOG}
_MODEL_CATALOG_CACHE_TTL_S = 300
_MODEL_CATALOG_TIMEOUT_S = 8
_model_catalog_cache: dict[str, tuple[float, list[str]]] = {}


def _default_model(provider: str) -> str:
    return os.environ.get("CLIPER_LLM_MODEL", _PROVIDER_DEFAULT_MODELS.get(provider, ""))


def _call_tool(name: str, args: dict[str, object]) -> dict[str, object]:
    registry = build_tool_specs(get_store())
    tool = next((spec for spec in registry if spec.get("name") == name), None)
    if tool is None:
        raise HTTPException(status_code=500, detail=f"tool not registered: {name}")
    result = tool["fn"](args)
    if not isinstance(result, dict):
        raise HTTPException(status_code=500, detail=f"tool returned invalid result: {name}")
    return result


def _provider_catalog() -> list[AgentProviderSpec]:
    """Return the catalog of providers the UI should offer the user.

    Filters out providers whose credentials aren't present on this machine —
    a missing API key means the user CAN'T pick that option, so showing it
    would only confuse them. When the key IS set but the call later errors
    (rate limit, bad model id, network), the provider stays visible so the
    runtime error is what the user sees, not a silent disappearance.

    ``auto`` shows up only if at least one underlying provider is configured;
    ``ollama`` is always shown (local server, no key needed).
    """
    from pipeline.llm_providers import available, is_provider_configured

    registered = set(available())
    specs: list[AgentProviderSpec] = []

    real_specs = [s for s in _PROVIDER_CATALOG if s.id in registered and is_provider_configured(s.id)]

    if real_specs:
        # Auto inherits whatever the resolved default provider supports —
        # the UI can render the same toggle set as if the user picked that
        # provider explicitly.
        default_provider_id = _default_provider()
        specs.append(
            AgentProviderSpec(
                id="auto",
                label="Auto",
                default_model=_default_model(default_provider_id),
                models=[],
                builtin_tools_supported=sorted(builtin_tools_supported(default_provider_id)),
                multimodal_support=sorted(multimodal_supported(default_provider_id)),
            )
        )

    for spec in real_specs:
        specs.append(
            AgentProviderSpec(
                id=spec.id,
                label=spec.label,
                default_model=_default_model(spec.id),
                models=_models_for_provider(spec),
                builtin_tools_supported=sorted(builtin_tools_supported(spec.id)),
                multimodal_support=sorted(multimodal_supported(spec.id)),
            )
        )

    # Third-party providers registered but not in our hand-curated catalog.
    # Surface them by name so the user knows they exist; assume configured
    # since we don't know their credential requirement.
    known = {spec.id for spec in _PROVIDER_CATALOG}
    for provider in sorted(registered - known):
        specs.append(
            AgentProviderSpec(
                id=provider,
                label=provider,
                default_model=_default_model(provider),
                models=[],
            )
        )
    return specs


def provider_models_map() -> dict[str, list[str]]:
    """Public surface: ``{provider_id: [model_id, ...]}`` for every known provider.

    Used by the settings route to power the CLIPER_LLM_MODEL dropdown so the
    user sees a curated list (with live fetches for openai / gemini /
    openrouter) instead of typing model ids by hand. Unlike :func:`_provider_catalog`
    this returns ALL providers in the static catalog regardless of whether
    their key is set — the settings UI uses it as a lookup table keyed off
    whatever provider the user has drafted in the dropdown, and an
    unconfigured provider can still have its model list previewed.
    """
    return {spec.id: list(_models_for_provider(spec)) for spec in _PROVIDER_CATALOG}


def _models_for_provider(spec: AgentProviderSpec) -> list[str]:
    fallback = list(spec.models)
    fetcher = {
        "gemini": _fetch_gemini_models,
        "openai": _fetch_openai_models,
        "openrouter": _fetch_openrouter_models,
        "ollama": _fetch_ollama_models,
    }.get(spec.id)
    if fetcher is None:
        return fallback

    now = time.monotonic()
    cached = _model_catalog_cache.get(spec.id)
    if cached and now - cached[0] < _MODEL_CATALOG_CACHE_TTL_S:
        return cached[1]

    try:
        models = fetcher()
    except Exception:
        return fallback

    if not models:
        return fallback

    models = _with_default_first(_default_model(spec.id), models)
    _model_catalog_cache[spec.id] = (now, models)
    return models


def _fetch_openai_models() -> list[str]:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return []

    payload = _fetch_json(
        "https://api.openai.com/v1/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    return sorted({
        model_id
        for model_id in _model_ids_from_payload(payload)
        if _is_openai_text_model(model_id)
    })


def _fetch_gemini_models() -> list[str]:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return []

    payload = _fetch_json(
        "https://generativelanguage.googleapis.com/v1beta/openai/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    return sorted({
        _strip_gemini_model_prefix(model_id)
        for model_id in _model_ids_from_payload(payload)
        if _is_gemini_text_model(_strip_gemini_model_prefix(model_id))
    })


def _fetch_ollama_models() -> list[str]:
    """List models pulled on the configured Ollama host.

    Ollama's GET /api/tags returns ``{"models": [{"name": "llama3.1:8b", ...}, ...]}``
    where ``name`` is the tag-qualified model id we pass back to /api/generate.
    Honors CLIPER_OLLAMA_HOST so users running Ollama on a remote box (or
    any non-default port) get the dropdown reflecting THAT host's models,
    not localhost. Empty / network-errored response falls through to the
    static catalog so the dropdown stays usable when the host is offline.
    """
    from pipeline.llm_providers.ollama import DEFAULT_HOST
    host = (os.environ.get("CLIPER_OLLAMA_HOST") or DEFAULT_HOST).rstrip("/")
    try:
        payload = _fetch_json(f"{host}/api/tags", {})
    except Exception:
        return []
    models: list[str] = []
    for item in payload.get("models", []):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if name:
            models.append(name)
    return sorted(set(models))


def _fetch_openrouter_models() -> list[str]:
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        return []

    payload = _fetch_json(
        "https://openrouter.ai/api/v1/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    models: list[str] = []
    for item in payload.get("data", []):
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or "").strip()
        if not model_id:
            continue
        output_modalities = item.get("output_modalities")
        if isinstance(output_modalities, list) and "text" not in output_modalities:
            continue
        models.append(model_id)
    return sorted(set(models))


def _fetch_json(url: str, headers: dict[str, str]) -> dict:
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=_MODEL_CATALOG_TIMEOUT_S) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload if isinstance(payload, dict) else {}


def _model_ids_from_payload(payload: dict) -> list[str]:
    ids: list[str] = []
    for item in payload.get("data", []):
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or "").strip()
        if model_id:
            ids.append(model_id)
    return ids


def _is_openai_text_model(model_id: str) -> bool:
    excluded = (
        "audio",
        "babbage",
        "computer-use",
        "dall-e",
        "davinci",
        "embedding",
        "image",
        "moderation",
        "realtime",
        "sora",
        "transcribe",
        "tts",
        "whisper",
    )
    if any(part in model_id for part in excluded):
        return False
    return model_id == "chat-latest" or model_id.startswith(("gpt-", "o"))


def _strip_gemini_model_prefix(model_id: str) -> str:
    return model_id.removeprefix("models/")


def _is_gemini_text_model(model_id: str) -> bool:
    excluded = (
        "aqa",
        "audio",
        "computer-use",
        "deep-research",
        "embedding",
        "image",
        "imagen",
        "live",
        "lyria",
        "nano-banana",
        "robotics",
        "tts",
        "veo",
    )
    if any(part in model_id for part in excluded):
        return False
    return model_id.startswith(("gemini-", "gemma-"))


def _with_default_first(default_model: str, models: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    if default_model:
        ordered.append(default_model)
        seen.add(default_model)
    for model in models:
        if model not in seen:
            ordered.append(model)
            seen.add(model)
    return ordered


def _default_provider() -> str:
    from pipeline.llm_providers import default_provider_name

    return default_provider_name()


def _serialize_session(s: dict) -> dict:
    return {
        "id": s["id"],
        "jobId": s.get("job_id"),
        "title": s.get("title", ""),
        "model": s.get("model", ""),
        "provider": s.get("provider", ""),
        "builtinTools": list(s.get("builtin_tools") or []),
        "tokensIn": int(s.get("tokens_in", 0) or 0),
        "tokensOut": int(s.get("tokens_out", 0) or 0),
        "costUsd": float(s.get("cost_usd", 0.0) or 0.0),
        "createdAt": s.get("created_at", ""),
        "updatedAt": s.get("updated_at", ""),
    }


def _serialize_message(m: dict) -> dict:
    """Project a stored row into the frontend Message shape."""
    role = m["role"]
    content = m.get("content") or {}
    if role == "user":
        text = content.get("text", "") if isinstance(content, dict) else str(content)
        display_text = content.get("display_text") if isinstance(content, dict) else None
        return {
            "id": f"u_{m['id']}",
            "role": "user",
            "text": display_text or text,
            "createdAt": m.get("created_at", ""),
        }
    text = content.get("text", "") if isinstance(content, dict) else ""
    return {
        "id": f"a_{m['id']}",
        "role": "assistant",
        "text": text,
        "toolCalls": [],
        "status": "done",
        "createdAt": m.get("created_at", ""),
    }


def _event_payload(event: AgentEvent) -> dict:
    """Convert a backend dataclass event into the frontend's camelCase JSON shape."""
    # Generic dataclass dump
    raw = asdict(event) if is_dataclass(event) else dict(event)  # type: ignore[arg-type]
    t = raw.get("type")

    if t == "token":
        return {"type": "token", "text": raw.get("text", "")}
    if t == "tool_call":
        return {"type": "tool_call", "toolCall": raw.get("tool_call", {})}
    if t == "tool_result":
        payload = {
            "type": "tool_result",
            "toolCallId": raw.get("tool_call_id", ""),
            "resultJson": raw.get("result_json", ""),
            "latencyMs": raw.get("latency_ms", 0),
        }
        if raw.get("cost_usd") is not None:
            payload["costUsd"] = raw.get("cost_usd")
        return payload
    if t == "tool_error":
        return {
            "type": "tool_error",
            "toolCallId": raw.get("tool_call_id", ""),
            "error": raw.get("error", ""),
        }
    if t == "tokens_used":
        return {
            "type": "tokens_used",
            "in": raw.get("in_", 0),
            "out": raw.get("out", 0),
            "costUsd": raw.get("cost_usd", 0.0),
        }
    if t == "done":
        return {"type": "done"}
    if t == "error":
        return {"type": "error", "error": raw.get("error", "")}
    return raw  # passthrough for forward-compat
