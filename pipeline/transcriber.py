"""Back-compat shim — `from pipeline.transcriber import transcribe` still works.

Real implementations live in :mod:`pipeline.transcribers.*` and are selected
by the ``CLIPER_TRANSCRIBER`` env var (default ``groq``) or the ``transcriber``
argument on ``run_pipeline_with_context``.
"""
from __future__ import annotations

from pipeline.transcribers import get_transcriber, supports_word_timestamps


def transcribe(audio_path: str, provider: str | None = None) -> dict[str, list[dict]]:
    """Run the configured transcriber. Returns ``{"segments", "words"}``."""
    fn = get_transcriber(provider)
    return fn(audio_path)


# ── Legacy helpers (kept for tests + Streamlit + main.py CLI) ──────────────────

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


# Re-export for older test imports
__all__ = ["transcribe", "segments_to_text", "supports_word_timestamps"]
