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

Tugas: pilih {num_clips} bagian PALING viral dari video ini. Setiap clip durasi {min_dur}-{max_dur} detik.

Kriteria viral score (0-100):
- 90-100: hook killer, insight mind-blowing, atau punchline emosional banget
- 70-89: menarik, momen lucu/emosional/insight kuat
- 50-69: lumayan engaging, tapi butuh konteks
- <50: skip (jangan kembalikan ini)

Setiap highlight harus:
- start/end yang presisi — JANGAN potong di tengah kalimat (lihat boundary segment terdekat)
- standalone — bisa dipahami tanpa konteks panjang
- punya hook yang catchy (1 kalimat pendek, max 8 kata, all caps boleh, ini bakal di-overlay di awal clip)

Balas HANYA JSON array berikut, tanpa markdown / penjelasan:
[
  {{
    "start": <float detik>,
    "end": <float detik>,
    "title": "<judul clip catchy max 6 kata>",
    "hook": "<hook overlay max 8 kata, attention-grabbing>",
    "reason": "<alasan singkat kenapa ini viral>",
    "virality_score": <int 0-100>
  }}
]

Urutkan dari virality_score TERTINGGI ke terendah.
"""


def detect_highlights(
    segments: list[dict],
    num_clips: int = 5,
    min_dur: int = 30,
    max_dur: int = 60,
) -> list[dict]:
    """
    Pake Gemini buat deteksi bagian paling viral dari transkrip.
    Return list of highlights sorted by virality_score desc:
      [{"start", "end", "title", "hook", "reason", "virality_score"}]
    """
    from pipeline.transcriber import segments_to_text

    transcript = segments_to_text(segments)
    prompt = PROMPT_TEMPLATE.format(
        transcript=transcript,
        num_clips=num_clips,
        min_dur=min_dur,
        max_dur=max_dur,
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

        score = h.get("virality_score", 50)
        try:
            score = max(0, min(100, int(score)))
        except (TypeError, ValueError):
            score = 50

        validated.append({
            "start": round(start, 2),
            "end": round(end, 2),
            "title": h.get("title", f"Clip {len(validated)+1}"),
            "hook": h.get("hook", h.get("title", "")),
            "reason": h.get("reason", ""),
            "virality_score": score,
        })

    validated.sort(key=lambda x: x["virality_score"], reverse=True)
    return validated
