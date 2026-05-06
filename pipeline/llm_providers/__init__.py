"""LLM provider registry for highlight detection.

Built-in providers, ordered by user budget tier:

- ``ollama``     — FREE local. Needs ``CLIPER_LLM_MODEL`` set to a pulled model
  (e.g. ``llama3.1:8b``, ``qwen2.5:7b``). Requires Ollama running on the host.
- ``gemini``     — Free dev tier + cheap paid (~$0.10/$0.40 per 1M tokens for
  Flash-Lite). Default. Requires ``GEMINI_API_KEY``.
- ``openai``     — gpt-4o-mini at $0.15/$0.60 per 1M. Requires ``OPENAI_API_KEY``.
- ``openrouter`` — One key, 300+ models, automatic fallback. Requires
  ``OPENROUTER_API_KEY``. Set ``CLIPER_LLM_MODEL`` to e.g.
  ``anthropic/claude-haiku-4.5`` or ``meta-llama/llama-3.3-70b-instruct``.

Selection precedence:

    detect_highlights(provider=...) > CLIPER_LLM_PROVIDER env > default "gemini"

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
    """Return a callable ``(prompt: str, model: str | None) -> raw_text: str``."""
    name = name or os.environ.get("CLIPER_LLM_PROVIDER", "gemini")
    if name not in _FACTORIES:
        raise ValueError(
            f"Unknown LLM provider {name!r}. Available: {', '.join(available())}"
        )
    return _FACTORIES[name]()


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


register("gemini", _gemini)
register("openai", _openai)
register("openrouter", _openrouter)
register("ollama", _ollama)
