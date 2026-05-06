"""OpenRouter provider — one API key, 300+ models, automatic provider fallback.

Set ``CLIPER_LLM_MODEL`` to the OpenRouter model slug, e.g.
``anthropic/claude-haiku-4.5``, ``meta-llama/llama-3.3-70b-instruct``,
``google/gemini-2.5-flash-lite``, ``openai/gpt-4o-mini``.

Requires ``OPENROUTER_API_KEY``.
"""
from __future__ import annotations

from .openai_chat import call as _openai_compatible_call


DEFAULT_MODEL = "google/gemini-2.5-flash-lite"


def call(prompt: str, model: str | None = None) -> str:
    return _openai_compatible_call(
        prompt,
        model=model,
        api_key_env="OPENROUTER_API_KEY",
        base_url="https://openrouter.ai/api/v1",
        default_model=DEFAULT_MODEL,
    )
