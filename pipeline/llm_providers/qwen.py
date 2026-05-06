"""Qwen / Dashscope provider — Alibaba Cloud's LLM service.

Uses the OpenAI-compatible mode of Dashscope so the existing openai SDK works
with just a base_url override. International endpoint by default; override with
``CLIPER_DASHSCOPE_BASE_URL`` for the China region.

Models: ``qwen-plus`` (default, balanced cost/quality) | ``qwen-max`` (best) |
``qwen-flash`` (cheapest) | ``qwen3-coder-plus`` etc.

Requires ``DASHSCOPE_API_KEY`` (alias: ``QWEN_API_KEY``).
"""
from __future__ import annotations

import os

from .openai_chat import call as _openai_compatible_call


DEFAULT_MODEL = "qwen-plus"
DEFAULT_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"


def call(prompt: str, model: str | None = None) -> str:
    # Accept either DASHSCOPE_API_KEY (canonical) or QWEN_API_KEY (alias)
    api_key_env = "DASHSCOPE_API_KEY" if os.environ.get("DASHSCOPE_API_KEY") else "QWEN_API_KEY"
    base_url = os.environ.get("CLIPER_DASHSCOPE_BASE_URL", DEFAULT_BASE_URL)
    return _openai_compatible_call(
        prompt,
        model=model,
        api_key_env=api_key_env,
        base_url=base_url,
        default_model=DEFAULT_MODEL,
    )
