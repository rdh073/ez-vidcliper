"""Tests for backend.job_store SQLite persistence."""
import pytest

from backend.job_store import JobStore, TERMINAL_STATUSES


@pytest.fixture
def store(tmp_path):
    s = JobStore(db_path=str(tmp_path / "jobs.db"))
    s.init_schema()
    return s


# ── creation ───────────────────────────────────────────────────────────────────

def test_create_job_persists_initial_state(store):
    job = store.create_job("abc", "https://x", {"num_clips": 3})
    assert job["id"] == "abc"
    assert job["status"] == "queued"
    assert job["progress"] == 0
    assert job["message"] == "Queued"
    assert job["settings"]["num_clips"] == 3


def test_get_job_missing_returns_none(store):
    assert store.get_job("nope") is None


# ── progress / status updates ──────────────────────────────────────────────────

def test_update_job_changes_status_and_progress(store):
    store.create_job("j1", "x", {})
    store.update_job("j1", status="processing", progress=42, message="halfway")
    job = store.get_job("j1")
    assert job["status"] == "processing"
    assert job["progress"] == 42
    assert job["message"] == "halfway"


def test_update_job_ignores_unknown_fields(store):
    store.create_job("j1", "x", {})
    store.update_job("j1", malicious_field="boom", status="processing")
    job = store.get_job("j1")
    assert job["status"] == "processing"
    assert "malicious_field" not in job


def test_update_job_no_fields_is_noop(store):
    store.create_job("j1", "x", {})
    before = store.get_job("j1")
    store.update_job("j1")
    after = store.get_job("j1")
    assert before["updated_at"] == after["updated_at"]


def test_mark_running_sets_processing_state(store):
    store.create_job("j1", "x", {})
    store.mark_running("j1", "kicking off")
    job = store.get_job("j1")
    assert job["status"] == "processing"
    assert job["progress"] == 5
    assert "kicking off" in job["message"]


# ── completion ─────────────────────────────────────────────────────────────────

CLIPS = [
    {
        "index": 1, "title": "First", "hook": "WOW",
        "virality_score": 90, "start": 0.0, "end": 30.0,
        "duration": 30.0, "format": "9:16", "reframe": "face",
        "clip_path": "/o/clip_01.mp4", "srt_path": "/o/clip_01.srt",
    },
    {
        "index": 2, "title": "Second", "hook": "OK",
        "virality_score": 70, "start": 30.0, "end": 60.0,
        "duration": 30.0, "format": "9:16", "reframe": "face",
        "clip_path": "/o/clip_02.mp4", "srt_path": "/o/clip_02.srt",
    },
]


def test_complete_job_persists_clips_and_status(store):
    store.create_job("j1", "x", {})
    store.complete_job("j1", CLIPS)

    job = store.get_job("j1")
    assert job["status"] == "completed"
    assert job["progress"] == 100
    assert job["completed_at"] is not None
    assert "Completed 2 clips" in job["message"]

    clips = store.get_clips("j1")
    assert len(clips) == 2
    assert clips[0]["clip_index"] == 1
    assert clips[0]["virality_score"] == 90
    assert clips[1]["title"] == "Second"


def test_complete_job_replaces_existing_clips(store):
    store.create_job("j1", "x", {})
    store.complete_job("j1", CLIPS)
    store.complete_job("j1", CLIPS[:1])  # rerun with fewer clips
    assert len(store.get_clips("j1")) == 1


def test_complete_job_handles_missing_optional_fields(store):
    store.create_job("j1", "x", {})
    minimal = [{"index": 1, "title": "Bare"}]
    store.complete_job("j1", minimal)
    clips = store.get_clips("j1")
    assert len(clips) == 1
    assert clips[0]["virality_score"] == 0  # defaults to 0


# ── failure ────────────────────────────────────────────────────────────────────

def test_fail_job_records_error(store):
    store.create_job("j1", "x", {})
    store.fail_job("j1", "ffmpeg blew up")
    job = store.get_job("j1")
    assert job["status"] == "failed"
    assert job["error"] == "ffmpeg blew up"
    assert job["completed_at"] is not None


# ── listing ────────────────────────────────────────────────────────────────────

def test_list_jobs_returns_in_desc_created_order(store):
    import time
    for i in range(3):
        store.create_job(f"j{i}", f"src{i}", {})
        time.sleep(0.01)
    jobs = store.list_jobs()
    assert [j["id"] for j in jobs] == ["j2", "j1", "j0"]


def test_list_jobs_includes_clip_count(store):
    store.create_job("j1", "x", {})
    store.complete_job("j1", CLIPS)
    jobs = store.list_jobs()
    assert jobs[0]["clip_count"] == 2


def test_list_jobs_respects_limit(store):
    for i in range(5):
        store.create_job(f"j{i}", "x", {})
    assert len(store.list_jobs(limit=2)) == 2


# ── terminal statuses ──────────────────────────────────────────────────────────

def _seed_clip(store: JobStore, **overrides):
    store.create_job("j1", "x", {})
    clip = {
        "index": 1, "title": "T", "hook": "", "reason": "",
        "start": 0.0, "end": 10.0, "duration": 10.0,
        "virality_score": 50,
    }
    clip.update(overrides)
    store.complete_job("j1", [clip])
    return store.get_clips("j1")[0]["id"]


# ── update_job status guard (no leaving terminal states without force) ────────

def test_update_job_allows_normal_forward_transitions(store):
    store.create_job("j1", "x", {})
    store.update_job("j1", status="processing", progress=10)
    assert store.get_job("j1")["status"] == "processing"


def test_update_job_rejects_leaving_completed_status(store):
    store.create_job("j1", "x", {})
    store.complete_job("j1", [])
    assert store.get_job("j1")["status"] == "completed"
    with pytest.raises(ValueError, match="already completed"):
        store.update_job("j1", status="processing")


def test_update_job_rejects_leaving_failed_status(store):
    store.create_job("j1", "x", {})
    store.fail_job("j1", "boom")
    with pytest.raises(ValueError, match="already failed"):
        store.update_job("j1", status="queued")


def test_update_job_force_overrides_terminal_guard(store):
    """Recovery / migration flows can pass force=True to retrigger a job."""
    store.create_job("j1", "x", {})
    store.complete_job("j1", [])
    store.update_job("j1", force=True, status="queued", progress=0)
    assert store.get_job("j1")["status"] == "queued"


def test_update_job_terminal_to_terminal_is_allowed(store):
    """completed → failed (or vice versa) bypasses the guard — terminal IS
    the destination, so we're not regressing."""
    store.create_job("j1", "x", {})
    store.complete_job("j1", [])
    store.update_job("j1", status="failed", error="late discovery")
    assert store.get_job("j1")["status"] == "failed"


def test_update_job_non_status_changes_after_terminal_pass_through(store):
    """Patching message/error after terminal is fine — only status transitions
    are guarded. Lets late workers attach diagnostics without flipping state."""
    store.create_job("j1", "x", {})
    store.complete_job("j1", [])
    store.update_job("j1", message="post-mortem note")
    assert store.get_job("j1")["message"] == "post-mortem note"
    assert store.get_job("j1")["status"] == "completed"


# ── job settings / transcript boundaries ──────────────────────────────────────

def test_update_job_settings_patches_decoded_settings(store):
    store.create_job("j1", "x", {"num_clips": 3, "template_id": None})

    updated = store.update_job_settings("j1", template_id=12)
    assert updated["settings"] == {"num_clips": 3, "template_id": 12}
    assert store.get_job("j1")["settings"]["template_id"] == 12


def test_update_job_settings_missing_job_returns_none(store):
    assert store.update_job_settings("missing", template_id=1) is None


def test_find_job_by_setting_returns_newest_match(store):
    store.create_job("j1", "x", {"_agent_idempotency_key": "same", "n": 1})
    store.create_job("j2", "x", {"_agent_idempotency_key": "same", "n": 2})

    found = store.find_job_by_setting("_agent_idempotency_key", "same")
    assert found["id"] == "j2"
    assert found["settings"]["n"] == 2


def test_find_job_by_setting_missing_returns_none(store):
    store.create_job("j1", "x", {"n": 1})
    assert store.find_job_by_setting("_agent_idempotency_key", "missing") is None


def test_get_job_transcript_decodes_persisted_context(store):
    transcript = {
        "segments": [{"start": 0.0, "end": 1.0, "text": "hello"}],
        "words": [{"start": 0.0, "end": 0.5, "word": "hello"}],
    }
    store.create_job("j1", "x", {})
    store.save_job_context(
        "j1",
        video_path="/tmp/source.mp4",
        transcript=transcript,
        scenes=[],
        in_w=1920,
        in_h=1080,
    )

    assert store.get_job_transcript("j1") == transcript


def test_get_job_transcript_missing_job_returns_none(store):
    assert store.get_job_transcript("missing") is None


def test_get_job_transcript_without_context_returns_empty_shape(store):
    store.create_job("j1", "x", {})
    assert store.get_job_transcript("j1") == {"segments": [], "words": []}


# ── update_clip invariants (start < end, duration auto-recompute) ─────────────

def test_update_clip_recomputes_duration_when_start_moves(store):
    cid = _seed_clip(store)
    out = store.update_clip(cid, start=2.0)
    assert out["start"] == 2.0
    assert out["end"] == 10.0
    assert out["duration"] == 8.0


def test_update_clip_recomputes_duration_when_end_moves(store):
    cid = _seed_clip(store)
    out = store.update_clip(cid, end=7.5)
    assert out["duration"] == 7.5


def test_update_clip_rejects_end_before_start(store):
    cid = _seed_clip(store)
    with pytest.raises(ValueError, match="end .* must be greater than start"):
        store.update_clip(cid, start=5.0, end=3.0)


def test_update_clip_rejects_end_equal_start(store):
    cid = _seed_clip(store)
    with pytest.raises(ValueError):
        store.update_clip(cid, start=5.0, end=5.0)


def test_update_clip_leaves_window_alone_when_only_metadata_changes(store):
    cid = _seed_clip(store)
    out = store.update_clip(cid, title="renamed", hook="new hook")
    assert out["title"] == "renamed"
    assert out["start"] == 0.0
    assert out["duration"] == 10.0


def test_update_clip_returns_none_for_missing_id(store):
    # No matching row → no validation either.
    out = store.update_clip(99999, start=1.0, end=2.0)
    assert out is None


def test_terminal_statuses_are_completed_and_failed():
    assert TERMINAL_STATUSES == {"completed", "failed"}
