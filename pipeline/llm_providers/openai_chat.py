"""OpenAI Chat Completions provider — gpt-4o-mini default.

Reusable for any OpenAI-compatible endpoint. The :mod:`openrouter` provider
wraps this with a base_url override.
"""
from __future__ import annotations

import os


DEFAULT_MODEL = "gpt-4o-mini"


def call(
    prompt: str,
    model: str | None = None,
    *,
    api_key_env: str = "OPENAI_API_KEY",
    base_url: str | None = None,
    default_model: str = DEFAULT_MODEL,
) -> str:
    try:
        from openai import OpenAI
    except ImportError as e:
        raise ImportError(
            "openai is required for the OpenAI / OpenRouter provider. "
            "Install with: pip install openai"
        ) from e

    client = OpenAI(
        api_key=os.environ[api_key_env],
        base_url=base_url,
    )
    response = client.chat.completions.create(
        model=model or os.environ.get("CLIPER_LLM_MODEL", default_model),
        messages=[{"role": "user", "content": prompt}],
        # Don't force JSON mode here — the prompt already says "JSON only" and
        # forcing response_format=json_object would break providers that don't
        # support it (e.g. some OpenRouter models).
        temperature=0.7,
    )
    return (response.choices[0].message.content or "").strip()
