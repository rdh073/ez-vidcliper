"""Groq Whisper Large v3 Turbo — the project default.

Free tier + ~$0.04/hr paid. Word timestamps natively supported.
Requires ``GROQ_API_KEY`` env var.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv
from groq import Groq

load_dotenv()


def transcribe(audio_path: str) -> dict[str, list[dict]]:
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    with open(audio_path, "rb") as f:
        response = client.audio.transcriptions.create(
            file=(os.path.basename(audio_path), f),
            model="whisper-large-v3-turbo",
            response_format="verbose_json",
            timestamp_granularities=["segment", "word"],
        )

    return {
        "segments": [_norm(s, "text") for s in (getattr(response, "segments", None) or [])],
        "words": [_norm(w, "word") for w in (getattr(response, "words", None) or [])],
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
