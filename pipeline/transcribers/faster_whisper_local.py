"""Local faster-whisper — fully free if you have CPU/GPU.

Install: ``pip install faster-whisper``

Word timestamps natively supported via ``word_timestamps=True``.
Configure via env::

    CLIPER_FW_MODEL=large-v3-turbo   # default; or large-v3 / medium / small / tiny
    CLIPER_FW_DEVICE=auto            # auto / cuda / cpu
    CLIPER_FW_COMPUTE=auto           # float16 / int8_float16 / int8 / float32
    CLIPER_FW_LANGUAGE=              # blank = autodetect; e.g. 'id' for Indonesian
"""
from __future__ import annotations

import os


def _build_model():
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise ImportError(
            "faster-whisper is required for transcriber='faster_whisper'. "
            "Install with: pip install faster-whisper"
        ) from e

    model_size = os.environ.get("CLIPER_FW_MODEL", "large-v3-turbo")
    device = os.environ.get("CLIPER_FW_DEVICE", "auto")
    compute_type = os.environ.get("CLIPER_FW_COMPUTE", "auto")

    # Reasonable auto defaults for compute_type when "auto"
    if compute_type == "auto":
        compute_type = "float16" if device in ("cuda", "auto") else "int8"

    return WhisperModel(model_size, device=device, compute_type=compute_type)


_MODEL_CACHE = None


def transcribe(audio_path: str) -> dict[str, list[dict]]:
    global _MODEL_CACHE
    if _MODEL_CACHE is None:
        _MODEL_CACHE = _build_model()

    language = os.environ.get("CLIPER_FW_LANGUAGE") or None

    segments_iter, _info = _MODEL_CACHE.transcribe(
        audio_path,
        word_timestamps=True,
        language=language,
        beam_size=5,
        vad_filter=True,
    )

    segments: list[dict] = []
    words: list[dict] = []
    for seg in segments_iter:
        segments.append({
            "start": float(seg.start),
            "end": float(seg.end),
            "text": (seg.text or "").strip(),
        })
        for w in (seg.words or []):
            text = (w.word or "").strip()
            if not text:
                continue
            words.append({
                "start": float(w.start),
                "end": float(w.end),
                "word": text,
            })

    return {"segments": segments, "words": words}
