"""YouTube most-replayed (retention) heatmap — real engagement signal.

YouTube exposes per-video viewer-retention data inside the watch-page
``ytInitialPlayerResponse`` JSON, no API key required. The shape (verified
against current youtube.com payloads):

    playerResponse.frameworkUpdates.entityBatchUpdate.mutations[]
        .payload.macroMarkersListEntity.markersList.markers[]
        - startMillis
        - durationMillis
        - intensityScoreNormalized   # 0.0 – 1.0

Some videos don't have a heatmap (low view count, fresh upload, age-gated,
private). We treat that as a no-op — return ``[]`` and let the caller proceed
without the boost.

Fail-open by design: any HTTP/parsing error returns an empty list, never
raises. The heatmap is a booster, not a hard dependency.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from typing import Any


WATCH_URL_TEMPLATE = "https://www.youtube.com/watch?v={vid}"
# Match `var ytInitialPlayerResponse = { ... };` in the watch page HTML.
# The terminating ``};`` is the JS statement end; we capture everything between
# the first `{` and the matching close found via brace counting (below).
_INITIAL_PLAYER_RE = re.compile(
    r"ytInitialPlayerResponse\s*=\s*(\{)"
)
_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


def fetch_heatmap(source: str) -> list[tuple[float, float, float]]:
    """Return ``[(start_s, end_s, intensity_norm), ...]`` or ``[]``.

    ``source`` may be a YouTube URL or a bare 11-char video id. Any other
    string returns ``[]`` immediately — non-YT sources never reach the
    network.
    """
    vid = extract_video_id(source)
    if not vid:
        return []
    try:
        html = _fetch_watch_html(vid)
        player = _extract_player_response(html)
        if player is None:
            return []
        markers = _walk_markers(player)
        if not markers:
            return []
        return [
            (
                int(m.get("startMillis", 0)) / 1000.0,
                (int(m.get("startMillis", 0)) + int(m.get("durationMillis", 0))) / 1000.0,
                float(m.get("intensityScoreNormalized", 0.0)),
            )
            for m in markers
            if "startMillis" in m and "durationMillis" in m
        ]
    except Exception:
        return []


def extract_video_id(source: str) -> str | None:
    """Parse ``source`` into an 11-char YouTube video id, or None."""
    if not source:
        return None
    s = source.strip()
    # Bare id
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    # Various URL shapes
    try:
        parsed = urllib.parse.urlparse(s)
    except Exception:
        return None
    if parsed.netloc.endswith("youtu.be"):
        path = parsed.path.lstrip("/")
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", path):
            return path
    if "youtube.com" in parsed.netloc:
        # /watch?v=XXX  or  /shorts/XXX  or  /embed/XXX
        if parsed.path == "/watch":
            qs = urllib.parse.parse_qs(parsed.query)
            v = qs.get("v", [None])[0]
            if v and re.fullmatch(r"[A-Za-z0-9_-]{11}", v):
                return v
        m = re.match(r"^/(shorts|embed|live)/([A-Za-z0-9_-]{11})", parsed.path)
        if m:
            return m.group(2)
    return None


def boost_for_window(
    start: float,
    end: float,
    heatmap: list[tuple[float, float, float]],
    *,
    top_pct: float = 0.20,
    max_boost: float = 5.0,
) -> float:
    """Score boost (0..max_boost) for a candidate clip's [start, end] window.

    Boost = ``max_boost`` × max-intensity within window, but only if that
    intensity ranks in the top ``top_pct`` of all heatmap markers (so we
    only boost genuine peaks, not the noisy baseline).

    Returns 0.0 if the window doesn't overlap any heatmap marker or no
    marker in the window crosses the percentile threshold.
    """
    if not heatmap or end <= start:
        return 0.0
    intensities = sorted((m[2] for m in heatmap), reverse=True)
    cutoff_idx = max(0, int(len(intensities) * top_pct) - 1)
    cutoff = intensities[cutoff_idx] if intensities else 1.0

    best = 0.0
    for m_start, m_end, m_intensity in heatmap:
        if m_end <= start or m_start >= end:
            continue
        if m_intensity < cutoff:
            continue
        if m_intensity > best:
            best = m_intensity
    return float(max_boost) * best


# ── Internals ────────────────────────────────────────────────────────────────

def _fetch_watch_html(video_id: str) -> str:
    url = WATCH_URL_TEMPLATE.format(vid=video_id)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": _USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status != 200:
            raise RuntimeError(f"watch page HTTP {resp.status}")
        return resp.read().decode("utf-8", errors="ignore")


def _extract_player_response(html: str) -> dict[str, Any] | None:
    """Find ``ytInitialPlayerResponse = { … };`` and parse the object."""
    match = _INITIAL_PLAYER_RE.search(html)
    if not match:
        return None
    start = match.start(1)
    # Walk forward, balancing braces, ignoring those inside strings.
    depth = 0
    i = start
    in_string = False
    string_quote = ""
    escape = False
    while i < len(html):
        ch = html[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == string_quote:
                in_string = False
        else:
            if ch in ('"', "'"):
                in_string = True
                string_quote = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    blob = html[start : i + 1]
                    try:
                        return json.loads(blob)
                    except json.JSONDecodeError:
                        return None
        i += 1
    return None


def _walk_markers(player: dict[str, Any]) -> list[dict[str, Any]]:
    """Pluck the markers list out of the framework-updates entity batch."""
    fw = (player.get("frameworkUpdates") or {}).get("entityBatchUpdate") or {}
    mutations = fw.get("mutations") or []
    for mut in mutations:
        payload = (mut or {}).get("payload") or {}
        ml_entity = payload.get("macroMarkersListEntity")
        if not isinstance(ml_entity, dict):
            continue
        markers_list = ml_entity.get("markersList") or {}
        # Heatmap entity is identified by markerType == "MARKER_TYPE_HEATMAP".
        if markers_list.get("markerType") not in (None, "MARKER_TYPE_HEATMAP"):
            continue
        markers = markers_list.get("markers") or []
        if markers:
            return list(markers)
    return []
