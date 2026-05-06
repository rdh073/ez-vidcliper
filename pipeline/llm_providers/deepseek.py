"""Deepseek provider — OpenAI-compatible endpoint at api.deepseek.com.

Models: ``deepseek-chat`` (V3, default) | ``deepseek-reasoner`` (R1).
Pricing as of 2026 Q2: V3 ~$0.27/$1.10 per 1M (cheap mode), R1 ~$0.55/$2.19
per 1M. Both have free tiers via the platform.

Requires ``DEEPSEEK_API_KEY``.
"""
from __future__ import annotations

from .openai_chat import call as _openai_compatible_call


DEFAULT_MODEL = "deepseek-chat"


def call(prompt: str, model: str | None = None) -> str:
    return _openai_compatible_call(
        prompt,
        model=model,
        api_key_env="DEEPSEEK_API_KEY",
        base_url="https://api.deepseek.com/v1",
        default_model=DEFAULT_MODEL,
    )
