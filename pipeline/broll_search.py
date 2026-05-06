"""Pexels Videos search — finds stock B-roll candidates.

Uses the public Pexels Videos API (https://www.pexels.com/api/documentation/#videos).
Auth: ``PEXELS_API_KEY`` env var. Free tier is generous (200 req/hr).

Returns lightweight result dicts so the dashboard can render thumbs without
exposing the API key. Each result carries:

    {
      "id":         <pexels id>,
      "duration":   <seconds>,
      "width":      <px>,
      "height":     <px>,
      "thumbnail":  <jpeg url>,
      "preview":    <best small video file url for inline preview>,
      "download":   <best HD url to fetch at render time>,
      "page_url":   <pexels.com page>,
      "user":       <photographer name>,
    }

No HTTP client dependency — uses urllib so this works without `requests`.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from typing import Any


PEXELS_VIDEO_SEARCH_URL = "https://api.pexels.com/videos/search"


def search_pexels_videos(
    query: str,
    *,
    per_page: int = 8,
    orientation: str | None = None,
) -> list[dict[str, Any]]:
    """Search Pexels for videos matching ``query`` and return result dicts.

    Wrapped in a circuit breaker keyed ``api:pexels`` so a flapping or
    rate-limited Pexels endpoint short-circuits subsequent calls for 30s
    instead of burning more of our 200 req/hr free-tier headroom.
    """
    api_key = os.environ.get("PEXELS_API_KEY")
    if not api_key:
        # Don't go through the breaker — this is a user-fixable config
        # error, not a Pexels-side outage.
        raise RuntimeError(
            "PEXELS_API_KEY is not set. Get a free key at "
            "https://www.pexels.com/api/ or use a different B-roll source."
        )

    from ._circuit_breaker import get_breaker

    breaker = get_breaker(
        "api:pexels",
        failure_threshold=3,   # tighter than LLMs — Pexels free tier is small
        reset_timeout=60.0,
        excluded_exceptions=(),  # all upstream HTTP failures should count
    )
    return breaker.call(_search_pexels_inner, query, api_key, per_page, orientation)


def _search_pexels_inner(
    query: str, api_key: str, per_page: int, orientation: str | None,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"query": query, "per_page": max(1, min(int(per_page), 24))}
    if orientation in ("portrait", "landscape", "square"):
        params["orientation"] = orientation
    url = f"{PEXELS_VIDEO_SEARCH_URL}?{urllib.parse.urlencode(params)}"

    req = urllib.request.Request(url, headers={"Authorization": api_key})
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Pexels API HTTP {resp.status}")
        payload = json.loads(resp.read().decode("utf-8"))

    out: list[dict[str, Any]] = []
    for v in payload.get("videos", []) or []:
        files = v.get("video_files") or []
        # Pick smallest mp4 ≥ 720p for preview, largest mp4 for download.
        preview = _pick_preview(files)
        download = _pick_download(files)
        pictures = v.get("video_pictures") or []
        thumb = pictures[0]["picture"] if pictures else (v.get("image") or "")
        out.append({
            "id": v.get("id"),
            "duration": float(v.get("duration") or 0),
            "width": int(v.get("width") or 0),
            "height": int(v.get("height") or 0),
            "thumbnail": str(thumb),
            "preview": str(preview or ""),
            "download": str(download or ""),
            "page_url": str(v.get("url") or ""),
            "user": str((v.get("user") or {}).get("name") or ""),
        })
    return out


def keywords_from_highlight(highlight: dict[str, Any]) -> list[str]:
    """Best-effort B-roll search seeds from a highlight dict.

    Prefers the LLM-supplied hashtags (already topic-focused), then falls back
    to the title. Keeps the list short — Pexels's relevance drops past a few
    keywords joined together.
    """
    tags = highlight.get("hashtags") or []
    if isinstance(tags, list) and tags:
        cleaned = [str(t).lstrip("#").replace("_", " ").strip() for t in tags]
        cleaned = [c for c in cleaned if c]
        if cleaned:
            return cleaned[:3]
    title = str(highlight.get("title") or "").strip()
    if title:
        return [title]
    return []


def _pick_preview(files: list[dict[str, Any]]) -> str | None:
    """Pick a smaller (≤720p) mp4 for inline UI preview."""
    mp4s = [f for f in files if (f.get("file_type") or "").endswith("mp4")]
    if not mp4s:
        return None
    candidates = [f for f in mp4s if int(f.get("height") or 0) <= 720]
    pick = min(candidates or mp4s, key=lambda f: int(f.get("height") or 0))
    return pick.get("link")


def _pick_download(files: list[dict[str, Any]]) -> str | None:
    """Pick the highest-quality mp4 ≤1080p for the actual render fetch."""
    mp4s = [f for f in files if (f.get("file_type") or "").endswith("mp4")]
    if not mp4s:
        return None
    capped = [f for f in mp4s if int(f.get("height") or 0) <= 1080]
    pick = max(capped or mp4s, key=lambda f: int(f.get("height") or 0))
    return pick.get("link")
