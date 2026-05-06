import os
import json
import re
from google import genai
from dotenv import load_dotenv

load_dotenv()


PROMPT_TEMPLATE = """
Kamu adalah AI editor video yang expert. Berikut adalah transkrip video lengkap dengan timestamp:

{transcript}

Tugas kamu: pilih {num_clips} bagian paling menarik dan engaging dari video ini yang cocok dijadikan short clip (durasi {min_dur}-{max_dur} detik).

Kriteria highlight yang bagus:
- Informasi yang mengejutkan atau insight menarik
- Momen emosional atau humor
- Poin utama yang berdampak
- Bagian yang bisa berdiri sendiri tanpa konteks panjang

Balas HANYA dalam format JSON array berikut, tanpa penjelasan tambahan:
[
  {{
    "start": <float detik>,
    "end": <float detik>,
    "reason": "<alasan singkat kenapa ini menarik>",
    "title": "<judul clip yang catchy>"
  }}
]
"""


def detect_highlights(
    segments: list[dict],
    num_clips: int = 5,
    min_dur: int = 30,
    max_dur: int = 60,
) -> list[dict]:
    """
    Pake Gemini buat deteksi bagian paling menarik dari transkrip.
    Return list of highlights: [{"start", "end", "reason", "title"}]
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

    # Bersihin response kalau ada markdown code block
    raw = re.sub(r"```(?:json)?", "", raw).strip().rstrip("```").strip()

    highlights = json.loads(raw)

    # Validasi & clamp durasi
    validated = []
    video_end = segments[-1]["end"] if segments else 0
    for h in highlights:
        start = max(0.0, float(h["start"]))
        end = float(h["end"])

        # Fix kalau Gemini return end < start (salah urutan)
        if end < start:
            start, end = min(start, end), max(start, end)

        # Clamp ke batas video
        start = min(start, video_end)
        end = min(end, video_end)

        dur = end - start
        if dur < min_dur:
            end = start + min_dur   # extend end, jangan batasi ke video_end
        if dur > max_dur:
            end = start + max_dur

        # Safety final: pastiin end selalu > start
        if end <= start:
            end = start + min_dur

        validated.append({
            "start": round(start, 2),
            "end": round(end, 2),
            "reason": h.get("reason", ""),
            "title": h.get("title", f"Clip {len(validated)+1}"),
        })

    return validated
