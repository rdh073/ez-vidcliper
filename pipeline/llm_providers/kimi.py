"""Kimi / Moonshot provider — Moonshot AI's LLM service.

OpenAI-compatible at api.moonshot.ai (international). Override with
``CLIPER_MOONSHOT_BASE_URL`` to point at api.moonshot.cn (China region).

Models: ``kimi-k2-0905-preview`` (default, long-context) | ``moonshot-v1-128k``
| ``moonshot-v1-32k``. Kimi K2 supports 200k context, useful for long
transcripts where Gemini Flash-Lite's 1M is overkill but gpt-4o-mini's 128k
is tight.

Requires ``MOONSHOT_API_KEY`` (alias: ``KIMI_API_KEY``).
"""
from __future__ import annotations

import os

from .openai_chat import call as _openai_compatible_call


DEFAULT_MODEL = "kimi-k2-0905-preview"
DEFAULT_BASE_URL = "https://api.moonshot.ai/v1"


def call(prompt: str, model: str | None = None) -> str:
    api_key_env = "MOONSHOT_API_KEY" if os.environ.get("MOONSHOT_API_KEY") else "KIMI_API_KEY"
    base_url = os.environ.get("CLIPER_MOONSHOT_BASE_URL", DEFAULT_BASE_URL)
    return _openai_compatible_call(
        prompt,
        model=model,
        api_key_env=api_key_env,
        base_url=base_url,
        default_model=DEFAULT_MODEL,
    )
