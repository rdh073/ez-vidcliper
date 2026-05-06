"""HTTP client for the public YTVid.Chat API used by agent tools."""
from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://ytvid.chat"
DEFAULT_TIMEOUT_SECONDS = 60.0


def ingest_video(video_url: str) -> dict[str, Any]:
    return _post("/api/upload", {"videoUrl": video_url})


def get_summary(video_id: str) -> dict[str, Any]:
    return _get("/api/summary", {"videoId": video_id})


def chat_with_video(
    *,
    video_id: str,
    user_id: str,
    query: str,
    chat_history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    return _post(
        "/api/chat",
        {
            "query": query,
            "videoId": video_id,
            "userId": user_id,
            "chatHistory": chat_history or [],
        },
    )


def _get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        response = httpx.get(_url(path), params=params, timeout=_timeout_seconds())
        response.raise_for_status()
        return _json_object(response)
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(_http_error_message(exc)) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"YTVid.Chat request failed: {exc}") from exc


def _post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        response = httpx.post(_url(path), json=payload, timeout=_timeout_seconds())
        response.raise_for_status()
        return _json_object(response)
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(_http_error_message(exc)) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"YTVid.Chat request failed: {exc}") from exc


def _json_object(response: httpx.Response) -> dict[str, Any]:
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("YTVid.Chat returned a non-object JSON response")
    return payload


def _http_error_message(exc: httpx.HTTPStatusError) -> str:
    detail = exc.response.text.strip()
    message = f"YTVid.Chat returned HTTP {exc.response.status_code}"
    return f"{message}: {detail}" if detail else message


def _url(path: str) -> str:
    return f"{_base_url().rstrip('/')}/{path.lstrip('/')}"


def _base_url() -> str:
    return os.environ.get("CLIPER_YTVID_BASE_URL", DEFAULT_BASE_URL)


def _timeout_seconds() -> float:
    raw = os.environ.get("CLIPER_YTVID_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS))
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError("CLIPER_YTVID_TIMEOUT must be a number of seconds") from exc
