import os
from groq import Groq
from dotenv import load_dotenv

load_dotenv()


def transcribe(audio_path: str) -> dict:
    """
    Transcribe audio pake Groq Whisper dengan word-level timestamps.
    Return dict:
      {
        "segments": [{"start", "end", "text"}, ...],
        "words":    [{"start", "end", "word"}, ...]
      }
    """
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    with open(audio_path, "rb") as f:
        response = client.audio.transcriptions.create(
            file=(os.path.basename(audio_path), f),
            model="whisper-large-v3-turbo",
            response_format="verbose_json",
            timestamp_granularities=["segment", "word"],
        )

    segments = [_norm(seg, text_key="text") for seg in (getattr(response, "segments", None) or [])]
    words_raw = getattr(response, "words", None) or []
    words = [_norm(w, text_key="word") for w in words_raw]

    return {"segments": segments, "words": words}


def _norm(item, text_key: str) -> dict:
    """Groq SDK kadang return dict, kadang object — normalisasi."""
    if isinstance(item, dict):
        return {
            "start": float(item["start"]),
            "end": float(item["end"]),
            text_key: str(item[text_key]).strip(),
        }
    return {
        "start": float(item.start),
        "end": float(item.end),
        text_key: str(getattr(item, text_key)).strip(),
    }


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
