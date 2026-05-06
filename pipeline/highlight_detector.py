"""Back-compat shim — `from pipeline.highlight_detector import detect_highlights`
still works. Real provider impls live in :mod:`pipeline.llm_providers`.
"""
from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

from pipeline.llm_providers import get_provider
from pipeline.llm_providers._validation import (
    CANONICAL_VIDEO_CLIPPER_PROMPT,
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
    source: str | None = None,
    audio_path: str | None = None,
) -> list[dict[str, Any]]:
    """Pick highlights using the configured LLM provider.

    Selection order: explicit ``provider`` arg > ``CLIPER_LLM_PROVIDER`` env
    > API-key-backed provider > Claude OAuth > "gemini".
    Model: explicit ``model`` arg > ``CLIPER_LLM_MODEL`` env > provider default.

    Real-engagement boosters (both fail-open):
      - ``source`` YouTube URL → retention heatmap boost (≤+5)
      - ``audio_path`` → RMS energy peak boost (≤+3)
    The LLM is still the load-bearing scorer; these ground its picks in
    audience-replay and acoustic-saliency signals.

    Final scores capped at 99 and a length-aware nudge biases toward the
    30-45s viral median (OpusClip 13.5M-clip empirical finding).
    """
    prompt = build_prompt(segments, num_clips, min_dur, max_dur, user_prompt)

    fn = get_provider(provider)
    raw = fn(prompt, model)

    highlights = parse_and_validate(raw, segments, min_dur, max_dur)
    highlights = _apply_heatmap_boost(highlights, source)
    highlights = _apply_audio_energy_boost(highlights, audio_path)
    highlights = _apply_length_nudge(highlights)
    highlights.sort(key=lambda x: x.get("virality_score", 0), reverse=True)
    return highlights


def _apply_heatmap_boost(
    highlights: list[dict[str, Any]],
    source: str | None,
) -> list[dict[str, Any]]:
    """YouTube retention heatmap boost — top-N% replay peaks add ≤+5."""
    if not source:
        return highlights
    from pipeline.yt_heatmap import boost_for_window, fetch_heatmap

    heatmap = fetch_heatmap(source)
    if not heatmap:
        return highlights
    for h in highlights:
        try:
            start = float(h.get("start", 0) or 0)
            end = float(h.get("end", start) or start)
        except (TypeError, ValueError):
            continue
        boost = boost_for_window(start, end, heatmap)
        if boost <= 0:
            continue
        new_score = min(100, int(h.get("virality_score", 0) or 0) + int(round(boost)))
        h["virality_score"] = new_score
        h["overall_score"] = new_score
        h["heatmap_boost"] = round(boost, 2)
    return highlights


def _apply_audio_energy_boost(
    highlights: list[dict[str, Any]],
    audio_path: str | None,
) -> list[dict[str, Any]]:
    """RMS-peak boost — laughs / applause / music drops add ≤+3."""
    if not audio_path:
        return highlights
    from pipeline.audio_energy import boost_for_window, find_peak_windows

    peaks = find_peak_windows(audio_path)
    if not peaks:
        return highlights
    for h in highlights:
        try:
            start = float(h.get("start", 0) or 0)
            end = float(h.get("end", start) or start)
        except (TypeError, ValueError):
            continue
        boost = boost_for_window(start, end, peaks)
        if boost <= 0:
            continue
        new_score = min(100, int(h.get("virality_score", 0) or 0) + int(round(boost)))
        h["virality_score"] = new_score
        h["overall_score"] = new_score
        h["audio_boost"] = round(boost, 2)
    return highlights


def _apply_length_nudge(
    highlights: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Bias scores toward the 30-45s viral median (OpusClip 13.5M study).

    +3 for 30-45s, +1 for 20-30 or 45-60, no change elsewhere. Capped at 99.
    """
    for h in highlights:
        try:
            start = float(h.get("start", 0) or 0)
            end = float(h.get("end", start) or start)
        except (TypeError, ValueError):
            continue
        dur = end - start
        if 30 <= dur <= 45:
            nudge = 3
        elif 20 <= dur < 30 or 45 < dur <= 60:
            nudge = 1
        else:
            nudge = 0
        if not nudge:
            continue
        new_score = min(100, int(h.get("virality_score", 0) or 0) + nudge)
        h["virality_score"] = new_score
        h["overall_score"] = new_score
        h["length_nudge"] = nudge
    return highlights


# Re-export for tests that previously patched these symbols
__all__ = ["detect_highlights", "PROMPT_TEMPLATE", "CANONICAL_VIDEO_CLIPPER_PROMPT"]
