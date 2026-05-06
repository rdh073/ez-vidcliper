"""Shared prompt + JSON validation logic for highlight detectors.

Every provider sends the same prompt and gets the same JSON back. Only the
network call differs. This module owns the prompt template and the validator.
"""
from __future__ import annotations

import json
import re
from typing import Any


PROMPT_TEMPLATE = """
Kamu adalah AI editor video viral yang expert (mirip OpusClip / Submagic).
Berikut transkrip lengkap video dengan timestamp:

{transcript}

{user_prompt_block}

Tugas: pilih {num_clips} bagian PALING viral dari video ini. Setiap clip durasi {min_dur}-{max_dur} detik.

Setiap highlight di-rate dengan 4 sub-score utama (0-100):
- hook_score (40% bobot): seberapa kuat 3 detik pertama bikin orang berhenti scroll
- flow_score (20% bobot): apakah clip standalone, kalimat lengkap, gak motong di tengah
- value_score (25% bobot): insight/edukasi/punchline/emosi yang dibawa
- trend_score (15% bobot): relevansi ke topik/format yang lagi trending sekarang

PLUS 4 hot-hook sub-score (0-100) untuk drama/reaction-driven content:
- conflict_score: ada friction, debat, contradicting POV, atau confrontation
- surprise_score: ada plot twist, pengakuan tak terduga, atau angle baru
- reaction_score: ada reaction yang ekspresif (tertawa keras, kaget, marah, dll)
- payoff_score: ada resolusi/punchline/conclusion yang memuaskan dalam window-nya

Plus 1 PENALTY (0-100, lebih tinggi = lebih buruk):
- context_penalty: berapa banyak setup dari sebelumnya yang dibutuhkan biar clip ini make sense
  (clip yang butuh banyak konteks luar = penalty tinggi)

overall_score = round(0.40*hook + 0.20*flow + 0.25*value + 0.15*trend)
                + 0.10*max(conflict, surprise, reaction)  # the "spike" of drama
                + 0.05*payoff
                - 0.10*context_penalty
Final clamped to 0-100.

Untuk tiap clip, kasih JUGA platform metadata:
- caption: caption media sosial (1-2 kalimat, hook-led, pake emoji yang relevan, max 220 char)
- hashtags: array of 5-8 hashtag relevan (tanpa tanda #, contoh ["mindset","selfimprovement"])
- cta: call-to-action pendek (max 8 kata, contoh "Save this for later")

Balas HANYA JSON array berikut, tanpa markdown / penjelasan:
[
  {{
    "start": <float detik>,
    "end": <float detik>,
    "title": "<judul clip catchy max 6 kata>",
    "hook": "<hook overlay max 8 kata, attention-grabbing>",
    "reason": "<alasan singkat kenapa ini viral>",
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
    "caption": "<caption sosmed>",
    "hashtags": ["tag1", "tag2", ...],
    "cta": "<CTA pendek>"
  }}
]

Urutkan dari overall_score TERTINGGI ke terendah.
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
        f"Catatan dari user — prioritaskan clip yang sesuai instruksi ini:\n\"{user_prompt.strip()}\"\n"
        if user_prompt and user_prompt.strip()
        else ""
    )
    return PROMPT_TEMPLATE.format(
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
