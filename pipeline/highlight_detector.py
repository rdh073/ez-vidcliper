"""Back-compat shim — `from pipeline.highlight_detector import detect_highlights`
still works. Real provider impls live in :mod:`pipeline.llm_providers`.
"""
from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

from pipeline.llm_providers import get_provider
from pipeline.llm_providers._validation import (
    PROMPT_TEMPLATE,
    build_prompt,
    parse_and_validate,
)

load_dotenv()


def detect_highlights(
    segments: list[dict],
    num_clips: int = 5,
    min_dur: int = 30,
    max_dur: int = 60,
    user_prompt: str | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> list[dict[str, Any]]:
    """Pick highlights using the configured LLM provider.

    Selection order: explicit ``provider`` arg > ``CLIPER_LLM_PROVIDER`` env > "gemini".
    Model: explicit ``model`` arg > ``CLIPER_LLM_MODEL`` env > provider default.
    """
    prompt = build_prompt(segments, num_clips, min_dur, max_dur, user_prompt)

    fn = get_provider(provider)
    raw = fn(prompt, model)

    return parse_and_validate(raw, segments, min_dur, max_dur)


# Re-export for tests that previously patched these symbols
__all__ = ["detect_highlights", "PROMPT_TEMPLATE"]
