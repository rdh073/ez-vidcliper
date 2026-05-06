"""Audio-energy peak detection — catches laughs, applause, music drops.

Uses the ``astats`` ffmpeg filter to dump per-frame RMS levels from an audio
file, then thresholds at a configurable percentile to find peak windows.
This complements transcript-based scoring: 2026 research (DAViHD, Beyond
Transcripts) shows acoustic energy carries strong saliency that text alone
misses — a podcast joke that lands hard reads the same on the transcript
as one that bombs.

Fail-open: any ffmpeg / parsing issue returns ``[]`` so the rest of the
pipeline proceeds without the boost.
"""
from __future__ import annotations

import re
import subprocess
from typing import Iterable


# astats emits one "lavfi.astats.Overall.RMS_level" entry per ``metadata=mode=print``
# call. We sample at 1 Hz for cheap detection — that's enough granularity for
# audience reaction events which last >0.5s.
_RMS_LINE_RE = re.compile(
    r"frame:(\d+)\s+pts:\d+\s+pts_time:([\d.]+).*?lavfi\.astats\.Overall\.RMS_level=(-?\d+\.\d+)",
    re.DOTALL,
)


def find_peak_windows(
    audio_path: str,
    *,
    sample_hz: float = 1.0,
    top_pct: float = 0.10,
    min_gap_s: float = 2.0,
) -> list[tuple[float, float, float]]:
    """Return ``[(start_s, end_s, rms_db), ...]`` for top-pct RMS peaks.

    Adjacent peaks within ``min_gap_s`` are merged into a single window.

    ``top_pct=0.10`` means "the loudest 10% of frames". A typical podcast
    laugh-reaction occupies the top 5-15%, so the default catches most of
    them without flagging the steady speaking baseline.
    """
    samples = _sample_rms_levels(audio_path, sample_hz=sample_hz)
    if not samples:
        return []

    rms_values = sorted((rms for _, rms in samples), reverse=True)
    cutoff_idx = max(0, int(len(rms_values) * top_pct) - 1)
    cutoff = rms_values[cutoff_idx] if rms_values else 0.0

    # Pick out frames above cutoff, then merge into windows.
    step = 1.0 / sample_hz
    peaks: list[tuple[float, float, float]] = []
    cur_start: float | None = None
    cur_end: float | None = None
    cur_max: float = -120.0

    for t, rms in samples:
        if rms >= cutoff:
            if cur_start is None:
                cur_start = t
                cur_end = t + step
                cur_max = rms
            else:
                # Extend if contiguous (within 1 step) or close enough to merge
                if t - (cur_end or t) <= min_gap_s:
                    cur_end = t + step
                    if rms > cur_max:
                        cur_max = rms
                else:
                    peaks.append((cur_start, cur_end or cur_start, cur_max))
                    cur_start = t
                    cur_end = t + step
                    cur_max = rms
    if cur_start is not None and cur_end is not None:
        peaks.append((cur_start, cur_end, cur_max))
    return peaks


def boost_for_window(
    start: float,
    end: float,
    peaks: list[tuple[float, float, float]],
    *,
    max_boost: float = 3.0,
) -> float:
    """Return a 0..max_boost score boost for a candidate window.

    A window earns the full boost if its [start, end] overlaps the loudest
    detected peak. Multiple overlapping peaks count as one (we use the
    loudest's rank).
    """
    if not peaks or end <= start:
        return 0.0
    overlapping = [
        (p_start, p_end, p_rms) for p_start, p_end, p_rms in peaks
        if p_end > start and p_start < end
    ]
    if not overlapping:
        return 0.0
    # Rank the overlapping peaks against ALL peaks so the boost reflects
    # "how high a peak this is" not just "did anything overlap".
    all_ranks = sorted(p_rms for _, _, p_rms in peaks)
    best = max(p_rms for _, _, p_rms in overlapping)
    rank = all_ranks.index(best) + 1
    rank_pct = rank / len(all_ranks)  # 1.0 = loudest
    return float(max_boost) * rank_pct


# ── Internals ────────────────────────────────────────────────────────────────

def _sample_rms_levels(
    audio_path: str, *, sample_hz: float,
) -> list[tuple[float, float]]:
    """Run ffmpeg + astats and return ``[(t_seconds, rms_db), ...]``.

    Returns ``[]`` on any error.
    """
    try:
        # Build a pipeline that:
        #   - resamples to ``sample_hz`` so each frame represents 1/sample_hz s
        #   - runs astats with metadata=mode=print to dump RMS to stderr
        #   - sends to null muxer
        period = 1.0 / sample_hz
        cmd = [
            "ffmpeg", "-nostats", "-hide_banner",
            "-i", audio_path,
            "-vn",
            "-af",
            f"asetnsamples=n=1024,astats=metadata=1:reset=1:length={period:.3f},"
            f"ametadata=mode=print:key=lavfi.astats.Overall.RMS_level",
            "-f", "null", "-",
        ]
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300,
        )
    except Exception:
        return []

    blob = (proc.stderr or "")
    return list(_parse_rms_blob(blob))


def _parse_rms_blob(blob: str) -> Iterable[tuple[float, float]]:
    """Yield ``(pts_time, rms_db)`` from astats stderr output."""
    for m in _RMS_LINE_RE.finditer(blob):
        try:
            t = float(m.group(2))
            rms = float(m.group(3))
        except (TypeError, ValueError):
            continue
        # astats emits ``-inf`` as ``-inf`` literal; finditer's group will be the
        # numeric we matched. ``-120`` is a safe floor for "silence".
        if rms < -120:
            rms = -120
        yield t, rms
