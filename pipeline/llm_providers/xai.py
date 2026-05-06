"""xAI / Grok provider — OpenAI-compatible endpoint at api.x.ai.

Models (verified live against api.x.ai/v1/models, May 2026):
  - ``grok-3-mini`` (default, cheapest)
  - ``grok-3`` (general purpose)
  - ``grok-4-fast-reasoning`` / ``grok-4-fast-non-reasoning``
  - ``grok-4-latest`` (frontier)
  - ``grok-code-fast-1`` (code-tuned)

The previously-shipped ``grok-2-latest`` was retired in early 2026.

Requires ``XAI_API_KEY``.
"""
from __future__ import annotations

from .openai_chat import call as _openai_compatible_call


DEFAULT_MODEL = "grok-3-mini"


def call(prompt: str, model: str | None = None) -> str:
    return _openai_compatible_call(
        prompt,
        model=model,
        api_key_env="XAI_API_KEY",
        base_url="https://api.x.ai/v1",
        default_model=DEFAULT_MODEL,
    )
