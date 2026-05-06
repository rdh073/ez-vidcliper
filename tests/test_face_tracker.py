"""Tests for pure helpers in face_tracker (no video/cv2 calls)."""
import pytest

cv2 = pytest.importorskip("cv2")  # face_tracker module imports cv2 at top

from pipeline.face_tracker import (
    _smooth_ema,
    _face_actually_seen,
    _apply_deadzone,
    _resolve_backend,
    _mediapipe_available,
)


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


# ── _apply_deadzone ────────────────────────────────────────────────────────────

def test_deadzone_holds_when_drift_too_small():
    samples = [(0.0, 0.50), (1.0, 0.51), (2.0, 0.52), (3.0, 0.53)]
    out = _apply_deadzone(samples, deadzone=0.05)
    assert [round(x, 2) for _, x in out] == [0.50, 0.50, 0.50, 0.50]


def test_deadzone_releases_when_drift_exceeds_threshold():
    samples = [(0.0, 0.50), (1.0, 0.55), (2.0, 0.56), (3.0, 0.65)]
    out = _apply_deadzone(samples, deadzone=0.05)
    # First sample 0.50, then jumps to 0.55 (exactly deadzone), holds 0.55, then to 0.65
    assert [round(x, 2) for _, x in out] == [0.50, 0.55, 0.55, 0.65]


def test_deadzone_zero_passes_through():
    samples = [(0.0, 0.50), (1.0, 0.51), (2.0, 0.49)]
    out = _apply_deadzone(samples, deadzone=0.0)
    assert out == samples


def test_deadzone_empty_input():
    assert _apply_deadzone([], deadzone=0.03) == []


# ── _resolve_backend ───────────────────────────────────────────────────────────

def test_resolve_haar_always_works():
    assert _resolve_backend("haar") == "haar"


def test_resolve_auto_returns_one_of_known_backends():
    backend = _resolve_backend("auto")
    assert backend in ("mediapipe", "haar")
    # auto should match the installed state
    assert backend == ("mediapipe" if _mediapipe_available() else "haar")


def test_resolve_unknown_backend_raises():
    with pytest.raises(ValueError, match="Unknown tracker backend"):
        _resolve_backend("yolov8")


def test_resolve_mediapipe_when_unavailable_raises(monkeypatch):
    monkeypatch.setattr("pipeline.face_tracker._mediapipe_available", lambda: False)
    with pytest.raises(RuntimeError, match="mediapipe is not installed"):
        _resolve_backend("mediapipe")


# ── SCRFD / InsightFace backend ────────────────────────────────────────────────

def test_resolve_scrfd_alias_insightface(monkeypatch):
    monkeypatch.setattr("pipeline.face_tracker._scrfd_available", lambda: True)
    assert _resolve_backend("scrfd") == "scrfd"
    assert _resolve_backend("insightface") == "scrfd"


def test_resolve_scrfd_when_unavailable_raises(monkeypatch):
    monkeypatch.setattr("pipeline.face_tracker._scrfd_available", lambda: False)
    with pytest.raises(RuntimeError, match="insightface is not installed"):
        _resolve_backend("scrfd")


def test_auto_prefers_scrfd_then_mediapipe_then_haar(monkeypatch):
    # SCRFD wins
    monkeypatch.setattr("pipeline.face_tracker._scrfd_available", lambda: True)
    monkeypatch.setattr("pipeline.face_tracker._mediapipe_available", lambda: True)
    assert _resolve_backend("auto") == "scrfd"
    # No SCRFD → MediaPipe
    monkeypatch.setattr("pipeline.face_tracker._scrfd_available", lambda: False)
    assert _resolve_backend("auto") == "mediapipe"
    # Neither → Haar
    monkeypatch.setattr("pipeline.face_tracker._mediapipe_available", lambda: False)
    assert _resolve_backend("auto") == "haar"
