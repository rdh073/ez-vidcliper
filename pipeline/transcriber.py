import os
from groq import Groq
from dotenv import load_dotenv

load_dotenv()


def transcribe(audio_path: str) -> list[dict]:
    """
    Transcribe audio pake Groq Whisper.
    Return list of segments: [{"start": float, "end": float, "text": str}]
    """
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    with open(audio_path, "rb") as f:
        response = client.audio.transcriptions.create(
            file=(os.path.basename(audio_path), f),
            model="whisper-large-v3-turbo",
            response_format="verbose_json",
            timestamp_granularities=["segment"],
        )

    segments = []
    for seg in response.segments:
        # Groq SDK bisa return object atau dict tergantung versi
        if isinstance(seg, dict):
            segments.append({
                "start": float(seg["start"]),
                "end": float(seg["end"]),
                "text": seg["text"].strip(),
            })
        else:
            segments.append({
                "start": float(seg.start),
                "end": float(seg.end),
                "text": seg.text.strip(),
            })

    return segments


def segments_to_text(segments: list[dict]) -> str:
    """Gabungin semua segment jadi plain text dengan timestamp."""
    lines = []
    for seg in segments:
        start = _fmt_time(seg["start"])
        end = _fmt_time(seg["end"])
        lines.append(f"[{start} --> {end}] {seg['text']}")
    return "\n".join(lines)


def _fmt_time(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"
