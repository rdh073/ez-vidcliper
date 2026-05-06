"""Vexa transcription service adapter.

Vexa exposes an OpenAI-style ``/v1/audio/transcriptions`` multipart endpoint.
This adapter keeps that HTTP detail at the transcriber boundary and returns the
pipeline's canonical ``{"segments": ..., "words": ...}`` shape.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

DEFAULT_BASE_URL = "http://192.9.132.230:8083"
DEFAULT_MODEL = "large-v3-turbo"
DEFAULT_LANGUAGE = "en"
DEFAULT_TIMESTAMP_GRANULARITIES = "word"
DEFAULT_TIMEOUT_SECONDS = 600.0


def transcribe(audio_path: str) -> dict[str, list[dict]]:
    try:
        import httpx
    except ImportError as e:
        raise ImportError(
            "httpx is required for transcriber='vexa'. Install with: pip install httpx"
        ) from e

    path = Path(audio_path)
    fields = _request_fields()
    url = f"{_base_url().rstrip('/')}/v1/audio/transcriptions"

    try:
        with path.open("rb") as audio_file:
            response = httpx.post(
                url,
                data=fields,
                files={"file": (path.name, audio_file, _content_type(path))},
                timeout=_timeout_seconds(),
            )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text.strip()
        message = f"Vexa transcription failed with HTTP {exc.response.status_code}"
        if detail:
            message = f"{message}: {detail}"
        raise RuntimeError(message) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"Vexa transcription request failed: {exc}") from exc

    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("Vexa transcription returned a non-object JSON response")
    return _normalize_response(payload)


def _request_fields() -> dict[str, str]:
    fields = {
        "model": _env_value(("CLIPER_VEXA_MODEL", "VEXA_MODEL"), DEFAULT_MODEL),
        "response_format": "verbose_json",
        "timestamp_granularities": _env_value(
            ("CLIPER_VEXA_TIMESTAMP_GRANULARITIES", "VEXA_TIMESTAMP_GRANULARITIES"),
            DEFAULT_TIMESTAMP_GRANULARITIES,
        ),
        "task": "transcribe",
        "temperature": _env_value(
            ("CLIPER_VEXA_TEMPERATURE", "VEXA_TEMPERATURE"), "0"
        ),
    }

    language = _env_value(
        ("CLIPER_VEXA_LANGUAGE", "VEXA_LANGUAGE"), DEFAULT_LANGUAGE
    ).strip()
    if language and language.lower() not in {"auto", "detect", "none"}:
        fields["language"] = language

    prompt = _env_value(("CLIPER_VEXA_PROMPT", "VEXA_PROMPT"), "").strip()
    if prompt:
        fields["prompt"] = prompt

    tier = _env_value(("CLIPER_VEXA_TRANSCRIPTION_TIER", "VEXA_TRANSCRIPTION_TIER"), "").strip()
    if tier:
        fields["transcription_tier"] = tier

    return fields


def _base_url() -> str:
    return _env_value(("CLIPER_VEXA_BASE_URL", "VEXA_BASE_URL"), DEFAULT_BASE_URL)


def _timeout_seconds() -> float:
    raw = _env_value(("CLIPER_VEXA_TIMEOUT", "VEXA_TIMEOUT"), str(DEFAULT_TIMEOUT_SECONDS))
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError("CLIPER_VEXA_TIMEOUT must be a number of seconds") from exc


def _env_value(names: tuple[str, ...], default: str) -> str:
    for name in names:
        value = os.environ.get(name)
        if value is not None:
            return value
    return default


def _content_type(path: Path) -> str:
    ext = path.suffix.lower()
    return {
        ".mp3": "audio/mpeg",
        ".mp4": "audio/mp4",
        ".mpeg": "audio/mpeg",
        ".mpga": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".wav": "audio/wav",
        ".webm": "audio/webm",
    }.get(ext, "application/octet-stream")


def _normalize_response(payload: dict[str, Any]) -> dict[str, list[dict]]:
    segments = [_normalize_segment(item) for item in _list(payload.get("segments"))]
    words_raw = _list(payload.get("words"))
    if words_raw:
        words = [_normalize_word(item) for item in words_raw]
    else:
        words = []
        for segment in _list(payload.get("segments")):
            for word in _list(_field(segment, "words")):
                words.append(_normalize_word(word))

    if not segments and str(payload.get("text") or "").strip():
        duration = _float_value(payload.get("duration"), default=0.0)
        segments.append(
            {
                "start": 0.0,
                "end": duration,
                "text": str(payload["text"]).strip(),
            }
        )

    return {"segments": segments, "words": words}


def _normalize_segment(item: Any) -> dict:
    return {
        "start": _float_value(_field(item, "start")),
        "end": _float_value(_field(item, "end")),
        "text": str(_field(item, "text") or "").strip(),
    }


def _normalize_word(item: Any) -> dict:
    text = _field(item, "word")
    if text is None:
        text = _field(item, "text")
    return {
        "start": _float_value(_field(item, "start")),
        "end": _float_value(_field(item, "end")),
        "word": str(text or "").strip(),
    }


def _field(item: Any, name: str) -> Any:
    if isinstance(item, dict):
        return item.get(name)
    return getattr(item, name, None)


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _float_value(value: Any, *, default: float | None = None) -> float:
    if value is None and default is not None:
        return default
    return float(value)
