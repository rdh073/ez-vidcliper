"""Transcriber providers — pick by name, configure by env / CLI / API.

Each module exposes a ``transcribe(audio_path: str) -> dict`` callable that
satisfies :class:`pipeline.contracts.Transcriber`.

Built-in providers (in priority order — cheap/free first):

- ``faster_whisper`` — local, free, requires `pip install faster-whisper`. Best
  for users with any modern CPU/GPU; word timestamps included.
- ``groq``           — free tier + cheap paid (~$0.04/hr). Default. Word timestamps.
- ``vexa``           — remote Vexa HTTP service. Word timestamps when the service
  is configured for word granularity.
- ``openai_whisper`` — managed, $0.006/min. Word timestamps.
- ``openai_gpt4o``   — managed, $0.003-$0.006/min, better WER but **no word
  timestamps** (karaoke disabled when this provider is selected).

Pick at runtime via ``CLIPER_TRANSCRIBER`` env var or per-job via API.
"""
from __future__ import annotations

import os
from typing import Callable


# Lazy registry — providers are imported only when actually selected so that
# missing optional deps (e.g. faster-whisper) don't break unrelated runs.
_FACTORIES: dict[str, Callable[[], Callable[[str], dict]]] = {}


def register(name: str, factory: Callable[[], Callable[[str], dict]]) -> None:
    """Register a transcriber factory (idempotent)."""
    _FACTORIES[name] = factory


def available() -> list[str]:
    return sorted(_FACTORIES.keys())


def get_transcriber(name: str | None = None) -> Callable[[str], dict]:
    """Return a transcriber callable by name (or env default)."""
    name = name or os.environ.get("CLIPER_TRANSCRIBER", "groq")
    if name not in _FACTORIES:
        raise ValueError(
            f"Unknown transcriber {name!r}. Available: {', '.join(available())}"
        )
    return _FACTORIES[name]()


def supports_word_timestamps(name: str) -> bool:
    """Some providers (gpt-4o-{mini-,}transcribe) lack word timestamps.

    Karaoke captions need them, so the pipeline should disable karaoke when the
    selected transcriber doesn't support them.
    """
    return name not in {"openai_gpt4o", "openai_gpt4o_mini"}


# ── Built-in registrations (lazy imports inside factories) ─────────────────────

def _groq_factory():
    from .groq import transcribe as fn
    return fn


def _faster_whisper_factory():
    from .faster_whisper_local import transcribe as fn
    return fn


def _openai_whisper_factory():
    from .openai_whisper import transcribe as fn
    return fn


def _openai_gpt4o_factory():
    from .openai_gpt4o import transcribe as fn
    return fn


def _vexa_factory():
    from .vexa import transcribe as fn
    return fn


def _fwhisper_remote_factory():
    from .fwhisper_remote import transcribe as fn
    return fn


register("groq", _groq_factory)
register("faster_whisper", _faster_whisper_factory)
register("openai_whisper", _openai_whisper_factory)
register("openai_gpt4o", _openai_gpt4o_factory)
register("openai_gpt4o_mini", _openai_gpt4o_factory)  # alias, model resolved internally
register("vexa", _vexa_factory)
register("fwhisper_remote", _fwhisper_remote_factory)
