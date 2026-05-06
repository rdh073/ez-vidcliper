"""LLM provider registry for highlight detection.

Built-in providers, ordered by user budget tier:

- ``claude_oauth``  — FREE for Claude Code subscribers (Pro/Max). Reads
  ``~/.claude/.credentials.json`` from the existing ``claude`` CLI login;
  calls Anthropic Messages API on the user's behalf. Default when those
  credentials exist.
- ``ollama``        — FREE local. Needs ``CLIPER_LLM_MODEL`` set to a pulled
  model (e.g. ``llama3.1:8b``). Requires Ollama running on the host.
- ``gemini``        — Free dev tier + cheap paid (~$0.10/$0.40 per 1M tokens
  for Flash-Lite). Default fallback when no Claude credentials.
- ``deepseek``      — DeepSeek V3/R1, very cheap (~$0.27/$1.10 per 1M).
- ``qwen``          — Alibaba Qwen via Dashscope OpenAI-compat mode.
- ``kimi``          — Moonshot Kimi K2 (200k context).
- ``xai``           — xAI Grok models.
- ``minimax``       — Minimax M2 / abab.
- ``anthropic_api`` — Direct Anthropic Messages API (uses ANTHROPIC_API_KEY,
  bills per-token). Prefer ``claude_oauth`` if you have a Pro/Max sub.
- ``openai``        — gpt-4o-mini at $0.15/$0.60 per 1M.
- ``openrouter``    — One key, 300+ models, automatic fallback.

Selection precedence:

    detect_highlights(provider=...) > CLIPER_LLM_PROVIDER env > auto

"auto" picks claude_oauth if credentials exist, else gemini.

Model override: ``CLIPER_LLM_MODEL`` env or ``model=`` arg.
"""
from __future__ import annotations

import os
from typing import Callable


_FACTORIES: dict[str, Callable[[], Callable]] = {}


def register(name: str, factory: Callable[[], Callable]) -> None:
    _FACTORIES[name] = factory


def available() -> list[str]:
    return sorted(_FACTORIES.keys())


def get_provider(name: str | None = None) -> Callable:
    """Return a callable ``(prompt: str, model: str | None) -> raw_text: str``.

    When ``name`` is None (and CLIPER_LLM_PROVIDER is unset), prefer Claude
    Code OAuth credentials if they exist locally, otherwise fall back to
    Gemini. Pass an explicit name to override.

    The returned callable is wrapped in a per-provider circuit breaker so a
    sustained outage on one provider doesn't keep eating timeouts across
    queued jobs. Config errors (ValueError, ImportError, FileNotFoundError,
    KeyError) are excluded from tripping — those are user-fixable, not
    upstream-flapping.
    """
    if name is None:
        name = os.environ.get("CLIPER_LLM_PROVIDER")
    if not name:
        # Auto-select: free Claude OAuth if logged in, else Gemini
        from .._claude_oauth_auth import is_available as _claude_logged_in
        name = "claude_oauth" if _claude_logged_in() else "gemini"
    if name not in _FACTORIES:
        raise ValueError(
            f"Unknown LLM provider {name!r}. Available: {', '.join(available())}"
        )

    inner_call = _FACTORIES[name]()
    return _wrap_with_breaker(name, inner_call)


def _wrap_with_breaker(provider: str, fn: Callable) -> Callable:
    """Return ``fn`` wrapped in the per-provider circuit breaker."""
    from .._circuit_breaker import get_breaker

    breaker = get_breaker(
        f"llm:{provider}",
        failure_threshold=5,
        reset_timeout=30.0,
        excluded_exceptions=(
            ValueError,           # Bad provider/model name, schema validation
            ImportError,          # SDK not installed — user fix
            FileNotFoundError,    # Missing credentials file — user fix
            KeyError,             # Missing env var — user fix
        ),
    )

    def call(prompt: str, model: str | None = None) -> str:
        return breaker.call(fn, prompt, model)

    # Preserve identity so callers (and tests) introspecting __module__ /
    # __name__ still see the underlying provider, not our wrapper.
    call.__wrapped__ = fn  # type: ignore[attr-defined]
    call.__module__ = getattr(fn, "__module__", call.__module__)
    call.__name__ = getattr(fn, "__name__", "call")
    call.__qualname__ = getattr(fn, "__qualname__", call.__qualname__)
    call.__doc__ = getattr(fn, "__doc__", None)
    return call


# ── Built-in registrations ─────────────────────────────────────────────────────

def _gemini():
    from .gemini import call as fn
    return fn


def _openai():
    from .openai_chat import call as fn
    return fn


def _openrouter():
    from .openrouter import call as fn
    return fn


def _ollama():
    from .ollama import call as fn
    return fn


def _claude_oauth():
    from .claude_oauth import call as fn
    return fn


def _anthropic_api():
    from .anthropic_api import call as fn
    return fn


def _deepseek():
    from .deepseek import call as fn
    return fn


def _qwen():
    from .qwen import call as fn
    return fn


def _kimi():
    from .kimi import call as fn
    return fn


def _xai():
    from .xai import call as fn
    return fn


def _minimax():
    from .minimax import call as fn
    return fn


register("gemini", _gemini)
register("openai", _openai)
register("openrouter", _openrouter)
register("ollama", _ollama)
register("claude_oauth", _claude_oauth)
register("anthropic_api", _anthropic_api)
register("deepseek", _deepseek)
register("qwen", _qwen)
register("kimi", _kimi)
register("xai", _xai)
register("minimax", _minimax)
