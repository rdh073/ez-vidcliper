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

"auto" picks an API-key-backed provider when configured, then falls back to
claude_oauth if credentials exist, else gemini.

Model override: ``CLIPER_LLM_MODEL`` env or ``model=`` arg.
"""
from __future__ import annotations

import os
from typing import Callable


_FACTORIES: dict[str, Callable[[], Callable]] = {}

_API_KEY_PROVIDER_ENVS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("anthropic_api", ("ANTHROPIC_API_KEY",)),
    ("deepseek", ("DEEPSEEK_API_KEY",)),
    ("gemini", ("GEMINI_API_KEY",)),
    ("openai", ("OPENAI_API_KEY",)),
    ("openrouter", ("OPENROUTER_API_KEY",)),
    ("qwen", ("DASHSCOPE_API_KEY", "QWEN_API_KEY")),
    ("kimi", ("MOONSHOT_API_KEY", "KIMI_API_KEY")),
    ("xai", ("XAI_API_KEY",)),
    ("minimax", ("MINIMAX_API_KEY",)),
)

# Providers that stay registered (and visible in the catalog when their key
# is set) but should NEVER win the auto-pick race. Keep them as opt-in via
# explicit ``--llm-provider`` / session-config selection. Deepseek lives
# here because its instruction-following on agent / tool-call workloads
# isn't comparable to the frontier providers and silently picking it just
# because DEEPSEEK_API_KEY happens to be exported degrades the UX.
_AUTO_PICK_EXCLUDE: frozenset[str] = frozenset({"deepseek"})


def register(name: str, factory: Callable[[], Callable]) -> None:
    _FACTORIES[name] = factory


def available() -> list[str]:
    return sorted(_FACTORIES.keys())


def default_provider_name() -> str:
    """Return the backend default LLM provider.

    Priority chain (highest first):

      1. Explicit ``CLIPER_LLM_PROVIDER`` — user said exactly what they want.
      2. ``claude_oauth`` when ``~/.claude/.credentials.json`` exists —
         Pro/Max subscription quota beats per-token API-key billing for the
         same model. The user already paid for the seat; auto-pick should
         honor that instead of silently routing to API-key billing.
      3. Any configured API-key provider (gemini, openai, anthropic_api,
         openrouter, etc.) in the order they appear in ``_API_KEY_PROVIDER_ENVS``.
      4. Final fallback: ``gemini`` (lowest-friction free-tier provider).
    """
    name = os.environ.get("CLIPER_LLM_PROVIDER")
    if name:
        return name

    from .._claude_oauth_auth import is_available as _claude_logged_in
    if _claude_logged_in():
        return "claude_oauth"

    api_key_provider = configured_api_key_provider()
    if api_key_provider:
        return api_key_provider

    return "gemini"


def configured_api_key_provider() -> str | None:
    """Return the first auto-pick-eligible provider with credentials set.

    Skips entries in :data:`_AUTO_PICK_EXCLUDE` so a provider can stay
    available for explicit selection without winning the auto-pick race.
    """
    for provider, env_names in _API_KEY_PROVIDER_ENVS:
        if provider in _AUTO_PICK_EXCLUDE:
            continue
        if any(_env_has_value(env_name) for env_name in env_names):
            return provider
    return None


def is_provider_configured(provider: str) -> bool:
    """Return True iff the given provider has the credentials it needs locally.

    The UI uses this to hide options the user can't actually pick (e.g. no
    ``GEMINI_API_KEY`` set → Gemini disappears from the dropdown). When the
    key IS present but the call later errors (rate limit, bad model id), the
    provider stays visible so the user sees the runtime error rather than
    mistaking config-missing for service-broken.

    Special cases:
      - ``ollama`` is always considered configured: it talks to a local
        server, no env key needed. If the server is down the runtime errors —
        which is the visible-error path the user wants.
      - ``claude_oauth`` checks for the credentials file (env-overridable
        via ``CLIPER_CLAUDE_CREDS`` for tests).
    """
    if provider == "ollama":
        return True
    if provider == "claude_oauth":
        from .._claude_oauth_auth import is_available as _claude_logged_in
        return bool(_claude_logged_in())
    for known_provider, env_names in _API_KEY_PROVIDER_ENVS:
        if known_provider == provider:
            return any(_env_has_value(name) for name in env_names)
    # Unknown provider: assume configured so we don't over-hide third-party
    # registrations the registry has but this map doesn't know about.
    return True


def has_live_provider_config() -> bool:
    """Whether auto runtime mode should use the live (pydantic-ai) adapter.

    Considers ANY known API key (including auto-pick-excluded providers like
    deepseek), since the user can still explicitly select them per-session.
    Auto-pick exclusion only narrows the *default* provider, not the set of
    providers that count as "configured at all".
    """
    if os.environ.get("CLIPER_LLM_PROVIDER"):
        return True
    for _provider, env_names in _API_KEY_PROVIDER_ENVS:
        if any(_env_has_value(env_name) for env_name in env_names):
            return True
    from .._claude_oauth_auth import is_available as _claude_logged_in
    return bool(_claude_logged_in())


def get_provider(name: str | None = None) -> Callable:
    """Return a callable ``(prompt: str, model: str | None) -> raw_text: str``.

    When ``name`` is None, use :func:`default_provider_name`. Pass an explicit
    name to override.

    The returned callable is wrapped in a per-provider circuit breaker so a
    sustained outage on one provider doesn't keep eating timeouts across
    queued jobs. Config errors (ValueError, ImportError, FileNotFoundError,
    KeyError) are excluded from tripping — those are user-fixable, not
    upstream-flapping.
    """
    if name is None:
        name = default_provider_name()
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


def _env_has_value(name: str) -> bool:
    return bool((os.environ.get(name) or "").strip())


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
