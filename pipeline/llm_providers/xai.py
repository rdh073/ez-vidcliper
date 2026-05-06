"""xAI / Grok provider — OpenAI-compatible endpoint at api.x.ai.

Models: ``grok-2-latest`` (default) | ``grok-4-latest`` | ``grok-code-fast-1``
| ``grok-2-vision-latest`` (multimodal).

Requires ``XAI_API_KEY``.
"""
from __future__ import annotations

from .openai_chat import call as _openai_compatible_call


DEFAULT_MODEL = "grok-2-latest"


def call(prompt: str, model: str | None = None) -> str:
    return _openai_compatible_call(
        prompt,
        model=model,
        api_key_env="XAI_API_KEY",
        base_url="https://api.x.ai/v1",
        default_model=DEFAULT_MODEL,
    )
