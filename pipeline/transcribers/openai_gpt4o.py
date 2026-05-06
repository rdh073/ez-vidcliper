"""OpenAI gpt-4o-{mini-,}transcribe — best WER, **but no word timestamps**.

When this provider is selected, the pipeline auto-disables karaoke captions.
Use only if you don't need word-pop and want the lowest WER. Configure model via::

    CLIPER_OPENAI_TRANSCRIBE_MODEL=gpt-4o-mini-transcribe   # default ($0.003/min)
    # or gpt-4o-transcribe ($0.006/min, slightly better WER)
"""
from __future__ import annotations

import os


def transcribe(audio_path: str) -> dict[str, list[dict]]:
    try:
        from openai import OpenAI
    except ImportError as e:
        raise ImportError(
            "openai is required for transcriber='openai_gpt4o'. "
            "Install with: pip install openai"
        ) from e

    model = os.environ.get(
        "CLIPER_OPENAI_TRANSCRIBE_MODEL",
        "gpt-4o-mini-transcribe",
    )
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    with open(audio_path, "rb") as f:
        response = client.audio.transcriptions.create(
            file=(os.path.basename(audio_path), f),
            model=model,
            response_format="json",
        )

    text = getattr(response, "text", "") or ""
    segments = [{"start": 0.0, "end": 0.0, "text": text.strip()}] if text else []
    # No word timestamps available on the gpt-4o family
    return {"segments": segments, "words": []}
