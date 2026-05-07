"""Remote Faster Whisper API transcriber.

Calls a self-hosted Faster Whisper HTTP server (e.g. the one exposing
``http://148.251.2.227:9001``):

  POST /v1/transcribe
    multipart/form-data:
      file              — the audio
      language          — ISO code or null for auto-detect
      beam_size         — int, default 5
      vad_filter        — bool, default true (trims silences)
      word_timestamps   — bool, REQUIRED true for our karaoke pipeline
      task              — "transcribe" | "translate" (we use transcribe)
      initial_prompt    — optional context/style hint

Response shape matches Faster Whisper's standard output: a top-level
``segments: [{start, end, text, words: [{word, start, end}, ...]}]``
that we flatten into our pipeline's ``{segments, words}`` contract.

Configuration env (all optional — server has its own baked-in defaults):
  CLIPER_FWHISPER_REMOTE_BASE_URL   default: http://148.251.2.227:9001
  CLIPER_FWHISPER_REMOTE_TIMEOUT    default: 600 (seconds)
  CLIPER_FWHISPER_REMOTE_LANGUAGE   default: ""  (server auto-detect)
  CLIPER_FWHISPER_REMOTE_BEAM_SIZE  default: 5
  CLIPER_FWHISPER_REMOTE_PROMPT     default: ""  (initial_prompt)
  CLIPER_FWHISPER_REMOTE_VAD_FILTER default: true

Trust boundary: this is an EXTERNAL service. Audio bytes leave the local
machine. Surface this in the settings UI's local/external taxonomy so
users see the trade.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any


DEFAULT_BASE_URL = "http://148.251.2.227:9001"
DEFAULT_TIMEOUT_SECONDS = 600.0
DEFAULT_BEAM_SIZE = 5
DEFAULT_VAD_FILTER = True


def transcribe(audio_path: str) -> dict[str, list[dict]]:
    try:
        import httpx
    except ImportError as e:
        raise ImportError(
            "httpx is required for transcriber='fwhisper_remote'. Install with: pip install httpx"
        ) from e

    path = Path(audio_path)
    fields = _request_fields()
    url = f"{_base_url().rstrip('/')}/v1/transcribe"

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
        message = f"fwhisper_remote transcription failed with HTTP {exc.response.status_code}"
        if detail:
            message = f"{message}: {detail}"
        raise RuntimeError(message) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"fwhisper_remote transcription request failed: {exc}") from exc

    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("fwhisper_remote transcription returned a non-object JSON response")
    return _normalize_response(payload)


# ── Request shape ────────────────────────────────────────────────────────────

def _request_fields() -> dict[str, str]:
    """Build the multipart form fields. Booleans go as 'true'/'false'
    strings since multipart serializes everything as strings."""
    fields: dict[str, str] = {
        "task": "transcribe",
        # word_timestamps is REQUIRED for our karaoke caption pipeline — we
        # never want this off, regardless of what the server's default is.
        "word_timestamps": "true",
        "vad_filter": _bool_env(
            "CLIPER_FWHISPER_REMOTE_VAD_FILTER", DEFAULT_VAD_FILTER,
        ),
    }

    # "auto" / blank = let the server choose (don't send a beam_size param).
    # Anything else is forwarded verbatim — server will 422 if it's not an int.
    beam_raw = (os.environ.get("CLIPER_FWHISPER_REMOTE_BEAM_SIZE") or "").strip().lower()
    if beam_raw and beam_raw != "auto":
        fields["beam_size"] = beam_raw

    # Optional model override. Single-model servers (148.251.2.227-style)
    # ignore unknown multipart fields harmlessly; OpenAI-compatible servers
    # honor `model`. Blank = server's preloaded default.
    model = (os.environ.get("CLIPER_FWHISPER_REMOTE_MODEL") or "").strip()
    if model:
        fields["model"] = model

    language = _env_value("CLIPER_FWHISPER_REMOTE_LANGUAGE", "").strip()
    if language and language.lower() not in {"auto", "detect", "none"}:
        fields["language"] = language

    prompt = _env_value("CLIPER_FWHISPER_REMOTE_PROMPT", "").strip()
    if prompt:
        fields["initial_prompt"] = prompt

    return fields


# ── Env helpers ──────────────────────────────────────────────────────────────

def _env_value(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None else value


def _bool_env(name: str, default: bool) -> str:
    raw = os.environ.get(name)
    if raw is None:
        return "true" if default else "false"
    return "true" if raw.strip().lower() in {"1", "true", "yes", "on"} else "false"


def _base_url() -> str:
    return _env_value("CLIPER_FWHISPER_REMOTE_BASE_URL", DEFAULT_BASE_URL)


def _timeout_seconds() -> float:
    raw = _env_value("CLIPER_FWHISPER_REMOTE_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS))
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError("CLIPER_FWHISPER_REMOTE_TIMEOUT must be a number of seconds") from exc


def _content_type(path: Path) -> str:
    ext = path.suffix.lower()
    return {
        ".mp3":  "audio/mpeg",
        ".mp4":  "audio/mp4",
        ".mpeg": "audio/mpeg",
        ".mpga": "audio/mpeg",
        ".m4a":  "audio/mp4",
        ".wav":  "audio/wav",
        ".webm": "audio/webm",
    }.get(ext, "application/octet-stream")


# ── Response shape ───────────────────────────────────────────────────────────

def _normalize_response(payload: dict[str, Any]) -> dict[str, list[dict]]:
    """Flatten the standard Faster Whisper response into our pipeline's
    {segments, words} contract.

    Faster Whisper returns segments with NESTED words; we keep both views
    because downstream code uses each (e.g. SRT export reads segments,
    karaoke ASS reads words).
    """
    segments_raw = _list(payload.get("segments"))
    segments = [_normalize_segment(item) for item in segments_raw]

    # Some servers also surface a top-level "words" array; prefer that when
    # present, otherwise flatten segment.words into our flat list.
    words_raw = _list(payload.get("words"))
    if words_raw:
        words = [_normalize_word(item) for item in words_raw]
    else:
        words = []
        for segment in segments_raw:
            for word in _list(_field(segment, "words")):
                words.append(_normalize_word(word))

    # Empty-segments fallback: if the server collapsed everything into a
    # single "text" field with a duration, synthesize one segment so the
    # pipeline isn't given an empty segments list.
    if not segments and str(payload.get("text") or "").strip():
        duration = _float_value(payload.get("duration"), default=0.0)
        segments.append({
            "start": 0.0,
            "end":   duration,
            "text":  str(payload["text"]).strip(),
        })

    return {"segments": segments, "words": words}


def _normalize_segment(item: Any) -> dict:
    return {
        "start": _float_value(_field(item, "start")),
        "end":   _float_value(_field(item, "end")),
        "text":  str(_field(item, "text") or "").strip(),
    }


def _normalize_word(item: Any) -> dict:
    return {
        # Faster Whisper sometimes uses "word" instead of "text" — accept both.
        "word":  str(_field(item, "word") or _field(item, "text") or "").strip(),
        "start": _float_value(_field(item, "start")),
        "end":   _float_value(_field(item, "end")),
    }


def _list(value: Any) -> list:
    if isinstance(value, list):
        return value
    return []


def _field(item: Any, name: str) -> Any:
    if isinstance(item, dict):
        return item.get(name)
    return None


def _float_value(raw: Any, default: float = 0.0) -> float:
    try:
        return float(raw) if raw is not None else default
    except (TypeError, ValueError):
        return default
