"""Minimax provider — OpenAI-compatible endpoint at api.minimaxi.chat.

International endpoint by default; override with ``CLIPER_MINIMAX_BASE_URL``
to switch to the China region (``api.minimax.chat``). Both speak the same
OpenAI-compatible chat completions schema.

Models: ``MiniMax-M2`` (default) | ``MiniMax-Text-01`` | ``abab6.5s-chat``.

Requires ``MINIMAX_API_KEY``.
"""
from __future__ import annotations

import os

from .openai_chat import call as _openai_compatible_call


DEFAULT_MODEL = "MiniMax-M2"
DEFAULT_BASE_URL = "https://api.minimaxi.chat/v1"


def call(prompt: str, model: str | None = None) -> str:
    base_url = os.environ.get("CLIPER_MINIMAX_BASE_URL", DEFAULT_BASE_URL)
    return _openai_compatible_call(
        prompt,
        model=model,
        api_key_env="MINIMAX_API_KEY",
        base_url=base_url,
        default_model=DEFAULT_MODEL,
    )
