"""OpenAI Whisper-1 endpoint — managed, $0.006/min, word timestamps supported."""
from __future__ import annotations

import os


def transcribe(audio_path: str) -> dict[str, list[dict]]:
    try:
        from openai import OpenAI
    except ImportError as e:
        raise ImportError(
            "openai is required for transcriber='openai_whisper'. "
            "Install with: pip install openai"
        ) from e

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    with open(audio_path, "rb") as f:
        response = client.audio.transcriptions.create(
            file=(os.path.basename(audio_path), f),
            model="whisper-1",
            response_format="verbose_json",
            timestamp_granularities=["segment", "word"],
        )

    segments_raw = getattr(response, "segments", None) or []
    words_raw = getattr(response, "words", None) or []

    return {
        "segments": [_norm(s, "text") for s in segments_raw],
        "words": [_norm(w, "word") for w in words_raw],
    }


def _norm(item, text_key: str) -> dict:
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
