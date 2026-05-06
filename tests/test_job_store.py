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

def test_terminal_statuses_are_completed_and_failed():
    assert TERMINAL_STATUSES == {"completed", "failed"}
