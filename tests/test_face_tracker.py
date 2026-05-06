"""Tests for pure helpers in face_tracker (no video/cv2 calls)."""
import pytest

cv2 = pytest.importorskip("cv2")  # face_tracker module imports cv2 at top

from pipeline.face_tracker import _smooth_ema, _face_actually_seen


# ── _smooth_ema ────────────────────────────────────────────────────────────────

def test_smooth_ema_empty():
    assert _smooth_ema([]) == []


def test_smooth_ema_single():
    out = _smooth_ema([(1.0, 0.5)], alpha=0.5)
    assert out == [(1.0, 0.5)]


def test_smooth_ema_keeps_first_unchanged():
    samples = [(0.0, 0.1), (1.0, 0.9), (2.0, 0.9)]
    out = _smooth_ema(samples, alpha=0.5)
    assert out[0] == (0.0, 0.1)


def test_smooth_ema_pulls_toward_target_smoothly():
    # Step from 0.0 → 1.0 should smooth, not jump
    samples = [(0.0, 0.0), (1.0, 1.0), (2.0, 1.0), (3.0, 1.0)]
    out = _smooth_ema(samples, alpha=0.4)
    xs = [x for _, x in out]
    # Each step monotonically approaches 1.0 but never overshoots
    assert xs[0] == 0.0
    assert 0.0 < xs[1] < 1.0
    assert xs[1] < xs[2] < xs[3]
    assert xs[-1] <= 1.0


def test_smooth_ema_alpha_one_passes_through():
    samples = [(0.0, 0.2), (1.0, 0.8)]
    out = _smooth_ema(samples, alpha=1.0)
    assert out[1][1] == pytest.approx(0.8)


def test_smooth_ema_alpha_zero_locks_to_first():
    samples = [(0.0, 0.2), (1.0, 0.8), (2.0, 0.5)]
    out = _smooth_ema(samples, alpha=0.0)
    # alpha=0 means new samples have no influence
    assert all(x == 0.2 for _, x in out)


# ── _face_actually_seen ────────────────────────────────────────────────────────

def test_face_seen_all_default_returns_all_false():
    # All samples at exactly 0.5 = default fallback, no real face
    samples = [(0.0, 0.5), (1.0, 0.5), (2.0, 0.5)]
    flags = _face_actually_seen(samples)
    assert flags == [False, False, False]


def test_face_seen_mixed():
    samples = [(0.0, 0.5), (1.0, 0.4), (2.0, 0.5)]
    flags = _face_actually_seen(samples)
    assert flags == [False, True, False]


def test_face_seen_all_real_faces():
    samples = [(0.0, 0.3), (1.0, 0.4), (2.0, 0.7)]
    flags = _face_actually_seen(samples)
    assert all(flags)
