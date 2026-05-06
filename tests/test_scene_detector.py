"""Tests for snap_to_scene (pure-logic, no PySceneDetect run)."""
from pipeline.scene_detector import snap_to_scene


def test_snap_empty_scenes_returns_unchanged():
    assert snap_to_scene(10.0, 20.0, []) == (10.0, 20.0)


def test_snap_within_tolerance_snaps_to_boundary():
    scenes = [(0.0, 9.5), (9.5, 21.0), (21.0, 30.0)]
    s, e = snap_to_scene(10.0, 20.5, scenes, tolerance=2.0)
    assert s == 9.5   # nearest boundary to 10.0
    assert e == 21.0  # nearest boundary to 20.5


def test_snap_outside_tolerance_keeps_original():
    scenes = [(0.0, 5.0), (5.0, 30.0)]
    s, e = snap_to_scene(15.0, 25.0, scenes, tolerance=2.0)
    # Boundaries are 0,5,30. 15.0 → nearest is 5.0 (Δ=10, > tol). Keep.
    assert s == 15.0
    assert e == 25.0


def test_snap_restores_end_when_collapse():
    # If both timestamps snap to the same boundary, end must remain valid
    scenes = [(0.0, 10.0), (10.0, 20.0)]
    s, e = snap_to_scene(9.5, 10.2, scenes, tolerance=2.0)
    # Both within 2s of 10.0 → both could snap to 10. Must keep end > start.
    assert e > s


def test_snap_uses_both_starts_and_ends_as_boundaries():
    scenes = [(0.0, 5.0), (5.0, 15.0)]
    # 4.0 closer to scene end 5.0 (Δ=1) than start 0.0 (Δ=4)
    s, _ = snap_to_scene(4.0, 100.0, scenes, tolerance=2.0)
    assert s == 5.0
