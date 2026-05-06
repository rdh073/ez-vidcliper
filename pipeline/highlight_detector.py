import os
import json
import re
from google import genai
from dotenv import load_dotenv

load_dotenv()


PROMPT_TEMPLATE = """
Kamu adalah AI editor video viral yang expert (mirip OpusClip / Submagic).
Berikut transkrip lengkap video dengan timestamp:

{transcript}

{user_prompt_block}

Tugas: pilih {num_clips} bagian PALING viral dari video ini. Setiap clip durasi {min_dur}-{max_dur} detik.

Setiap highlight di-rate dengan 4 sub-score (0-100), lalu overall_score = rata-rata terbobot:
- hook_score (40% bobot): seberapa kuat 3 detik pertama bikin orang berhenti scroll
- flow_score (20% bobot): apakah clip standalone, kalimat lengkap, gak motong di tengah
- value_score (25% bobot): insight/edukasi/punchline/emosi yang dibawa
- trend_score (15% bobot): relevansi ke topik/format yang lagi trending sekarang

overall_score = round(0.40*hook + 0.20*flow + 0.25*value + 0.15*trend)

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
    "overall_score": <int 0-100>,
    "caption": "<caption sosmed>",
    "hashtags": ["tag1", "tag2", ...],
    "cta": "<CTA pendek>"
  }}
]

Urutkan dari overall_score TERTINGGI ke terendah.
"""


def detect_highlights(
    segments: list[dict],
    num_clips: int = 5,
    min_dur: int = 30,
    max_dur: int = 60,
    user_prompt: str | None = None,
) -> list[dict]:
    """
    Pake Gemini buat deteksi bagian paling viral dari transkrip.
    Return list of highlights sorted by overall_score desc:
      [{"start", "end", "title", "hook", "reason",
        "hook_score", "flow_score", "value_score", "trend_score", "overall_score",
        "virality_score" (= overall_score for back-compat),
        "caption", "hashtags", "cta"}]

    user_prompt: optional natural-language guidance from the user, e.g.
      "Focus on moments where the speaker discusses pricing strategy."
    """
    from pipeline.transcriber import segments_to_text

    transcript = segments_to_text(segments)
    user_prompt_block = (
        f"Catatan dari user — prioritaskan clip yang sesuai instruksi ini:\n\"{user_prompt.strip()}\"\n"
        if user_prompt and user_prompt.strip()
        else ""
    )
    prompt = PROMPT_TEMPLATE.format(
        transcript=transcript,
        num_clips=num_clips,
        min_dur=min_dur,
        max_dur=max_dur,
        user_prompt_block=user_prompt_block,
    )

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model="models/gemini-2.5-flash-lite",
        contents=prompt,
    )
    raw = response.text.strip()
    raw = re.sub(r"```(?:json)?", "", raw).strip().rstrip("```").strip()

    highlights = json.loads(raw)

    validated = []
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

        # Prefer model's overall, else weighted recompute, else legacy virality_score, else 50
        provided_overall = h.get("overall_score", h.get("virality_score"))
        if provided_overall is not None:
            overall = _clamp_score(provided_overall)
        elif any(v is not None for v in [
            h.get("hook_score"), h.get("flow_score"),
            h.get("value_score"), h.get("trend_score"),
        ]):
            overall = round(
                0.40 * sub_scores["hook_score"]
                + 0.20 * sub_scores["flow_score"]
                + 0.25 * sub_scores["value_score"]
                + 0.15 * sub_scores["trend_score"]
            )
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
            "overall_score": overall,
            "virality_score": overall,  # back-compat alias
            "caption": str(h.get("caption", "")).strip(),
            "hashtags": hashtags,
            "cta": str(h.get("cta", "")).strip(),
        })

    validated.sort(key=lambda x: x["overall_score"], reverse=True)
    return validated


def _clamp_score(value) -> int:
    if value is None:
        return 50
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return 50
