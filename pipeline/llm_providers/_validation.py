"""Shared prompt + JSON validation logic for highlight detectors.

Every provider sends the same prompt and gets the same JSON back. Only the
network call differs. This module owns the prompt template and the validator.
"""
from __future__ import annotations

import json
import re
from typing import Any


CANONICAL_VIDEO_CLIPPER_PROMPT = """
BUILT-IN CANONICAL PROMPT — AI VIDEO CLIPPER 2026

Role: act as a senior short-form editor and highlight strategist for
TikTok, Instagram Reels, YouTube Shorts, and platform-specific exports.

Core operating rules:
- Be instruction-driven. If the user provides a note, treat it as the primary
  selection intent and ground it in exact transcript moments.
- Interpret the user's note as a clip-finding brief: subject, speaker,
  visual object, action, emotion, sound cue, topic, scene, or compilation
  theme. Do not treat it as a request to apply render effects, change aspect
  ratio, clean audio, or force duration outside the configured limits.
- Rank moments by evidence, not vibes. Use transcript content directly, and
  use explicit timestamped cues when present (laughter, applause, argument,
  surprise, demo, reveal, audience response, silence, or payoff).
- Do not invent visual/audio events that are not present in the provided
  transcript or metadata. If visual context is absent, score from spoken
  content, sentence flow, and timestamp boundaries only.
- Prefer clips that stand alone: a cold viewer should understand the setup,
  tension/value, and payoff without watching earlier context.
- Prefer natural cut points: complete sentences, clean pauses, intact
  speaker turns, and no mid-word or mid-sentence cuts.
- For compilations, choose multiple distinct moments matching the same
  requested theme instead of adjacent duplicates.
"""


PROMPT_TEMPLATE = """
{canonical_prompt}

You are a senior short-form video editor (think OpusClip / Submagic / Klap).
Below is the full transcript of a long-form video with timestamps:

{transcript}

{user_prompt_block}

TASK
Pick the {num_clips} MOST viral moments from this video. Each clip MUST be
between {min_dur} and {max_dur} seconds long.

⚠️ FFMPEG TIME CONTRACT — STRICT
- ``start`` and ``end`` are absolute seconds from the start of the video,
  usable directly with ``ffmpeg -ss <start> -to <end> -i <input> ...``.
- Numbers only, up to 3 decimal places (e.g. 12.350, not "12.35s" or "12:35").
- Enforce 0 ≤ start < end ≤ end_of_video.
- Each clip duration must be in [{min_dur}, {max_dur}] seconds.
- Prefer starting 0.2-0.4 s BEFORE the hook utterance and ending 0.2-0.4 s
  AFTER the payoff so the cut sits on natural silence.
- Never cut in the middle of a word or sentence.

EXCLUSIONS
- No generic intros / outros / sponsorship-only segments.
- No clips shorter than {min_dur}s or longer than {max_dur}s.
- No clips that need heavy outside context to make sense — penalize those
  with a high ``context_penalty`` and de-prioritize them.

LANGUAGE
The transcript may be in any language. ALL generated text fields (``title``,
``hook``, ``reason``, ``caption``, ``hashtags``, ``cta``) MUST mirror the
language of the transcript itself — do NOT translate to English unless the
transcript is already English.

SCORING
Eight sub-scores plus one penalty, each integer 0-100:

  Core 4 (the OpusClip model):
  - hook_score   (40% weight): how hard the opening 3s stops the scroll
  - flow_score   (20% weight): standalone, complete sentence, clean cut
  - value_score  (25% weight): insight / education / punchline / emotion
  - trend_score  (15% weight): aligns with current viral formats / topics

  Hot-hook 4 (for drama / reaction-heavy content):
  - conflict_score: friction, debate, opposing POVs, confrontation
  - surprise_score: plot twist, unexpected reveal, fresh angle
  - reaction_score: expressive reaction (loud laugh, shock, anger, awe)
  - payoff_score:   satisfying resolution / punchline / conclusion within
                    the clip window itself

  Penalty (higher = worse, subtracted from overall):
  - context_penalty: how much prior context is needed for this clip to land

  overall_score (final 0-100):
    = round( 0.40*hook + 0.20*flow + 0.25*value + 0.15*trend
           + 0.10*max(conflict, surprise, reaction)   # drama "spike"
           + 0.05*payoff
           - 0.10*context_penalty )
    clamped to [0, 100].

PER-CLIP PLATFORM METADATA
- caption:  social-media caption (1-2 sentences, hook-led, relevant emoji,
            max 220 characters)
- hashtags: array of 5-8 relevant tags WITHOUT the # prefix
            (e.g. ["mindset", "selfimprovement"])
- cta:      short call-to-action, max 8 words (e.g. "Save this for later")

OUTPUT — return ONLY this JSON array. No markdown fences, no prose, no
preamble. Exactly the schema below.

[
  {{
    "start": <float seconds>,
    "end": <float seconds>,
    "title": "<catchy clip title, max 6 words>",
    "hook": "<on-screen hook overlay, max 8 words, ALL CAPS-friendly>",
    "reason": "<one short sentence: why this is the right cut>",
    "hook_score": <int 0-100>,
    "flow_score": <int 0-100>,
    "value_score": <int 0-100>,
    "trend_score": <int 0-100>,
    "conflict_score": <int 0-100>,
    "surprise_score": <int 0-100>,
    "reaction_score": <int 0-100>,
    "payoff_score": <int 0-100>,
    "context_penalty": <int 0-100>,
    "overall_score": <int 0-100>,
    "caption": "<social caption>",
    "hashtags": ["tag1", "tag2", ...],
    "cta": "<short CTA>"
  }}
]

Sort the array by ``overall_score`` DESCENDING.
"""


def build_prompt(
    segments: list[dict],
    num_clips: int,
    min_dur: int,
    max_dur: int,
    user_prompt: str | None,
) -> str:
    from pipeline.transcriber import segments_to_text
    transcript = segments_to_text(segments)
    user_prompt_block = (
        f"USER NOTE — prioritize clips that match this instruction:\n\"{user_prompt.strip()}\"\n"
        if user_prompt and user_prompt.strip()
        else ""
    )
    return PROMPT_TEMPLATE.format(
        canonical_prompt=CANONICAL_VIDEO_CLIPPER_PROMPT.strip(),
        transcript=transcript,
        num_clips=num_clips,
        min_dur=min_dur,
        max_dur=max_dur,
        user_prompt_block=user_prompt_block,
    )


def parse_and_validate(
    raw: str,
    segments: list[dict],
    min_dur: int,
    max_dur: int,
) -> list[dict[str, Any]]:
    """Parse LLM JSON output, clamp/fix common defects, return validated list."""
    raw = raw.strip()
    raw = re.sub(r"```(?:json)?", "", raw).strip().rstrip("```").strip()

    highlights = json.loads(raw)

    validated: list[dict[str, Any]] = []
    video_end = segments[-1]["end"] if segments else 0
    for h in highlights:
        start = max(0.0, float(h["start"]))
        end = float(h["end"])

        if end < start:
            start, end = min(start, end), max(start, end)

        start = min(start, video_end)
        end = min(end, video_end)

        dur = end - start
        if dur < min_dur:
            end = start + min_dur
        if dur > max_dur:
            end = start + max_dur

        if end <= start:
            end = start + min_dur

        sub_scores = {
            "hook_score": _clamp_score(h.get("hook_score")),
            "flow_score": _clamp_score(h.get("flow_score")),
            "value_score": _clamp_score(h.get("value_score")),
            "trend_score": _clamp_score(h.get("trend_score")),
        }
        # Hot-hook sub-scores (Phase: research-driven). Default 0 when absent
        # so older providers / cached responses don't get a fake drama bump.
        hot_hook = {
            "conflict_score": _clamp_score(h.get("conflict_score"), default=0),
            "surprise_score": _clamp_score(h.get("surprise_score"), default=0),
            "reaction_score": _clamp_score(h.get("reaction_score"), default=0),
            "payoff_score":   _clamp_score(h.get("payoff_score"),   default=0),
            "context_penalty": _clamp_score(h.get("context_penalty"), default=0),
        }

        # LLM-provided overall_score wins (back-compat for callers that send
        # their own composed score). Recompute from sub-scores only when the
        # LLM omitted overall but provided components.
        provided_overall = h.get("overall_score", h.get("virality_score"))
        if provided_overall is not None:
            overall = _clamp_score(provided_overall)
        elif any(
            h.get(k) is not None
            for k in (
                "hook_score", "flow_score", "value_score", "trend_score",
                "conflict_score", "surprise_score", "reaction_score",
                "payoff_score", "context_penalty",
            )
        ):
            spike = max(
                hot_hook["conflict_score"],
                hot_hook["surprise_score"],
                hot_hook["reaction_score"],
            )
            overall = round(
                0.40 * sub_scores["hook_score"]
                + 0.20 * sub_scores["flow_score"]
                + 0.25 * sub_scores["value_score"]
                + 0.15 * sub_scores["trend_score"]
                + 0.10 * spike
                + 0.05 * hot_hook["payoff_score"]
                - 0.10 * hot_hook["context_penalty"]
            )
            overall = max(0, min(100, overall))
        else:
            overall = 50

        hashtags = h.get("hashtags") or []
        if not isinstance(hashtags, list):
            hashtags = []
        hashtags = [
            str(tag).strip().lstrip("#")
            for tag in hashtags if str(tag).strip()
        ][:10]

        validated.append({
            "start": round(start, 2),
            "end": round(end, 2),
            "title": h.get("title", f"Clip {len(validated)+1}"),
            "hook": h.get("hook", h.get("title", "")),
            "reason": h.get("reason", ""),
            **sub_scores,
            **hot_hook,
            "overall_score": overall,
            "virality_score": overall,
            "caption": str(h.get("caption", "")).strip(),
            "hashtags": hashtags,
            "cta": str(h.get("cta", "")).strip(),
        })

    validated.sort(key=lambda x: x["overall_score"], reverse=True)
    return validated


def _clamp_score(value, *, default: int = 50) -> int:
    if value is None:
        return default
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return default
