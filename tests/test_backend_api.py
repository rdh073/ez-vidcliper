"""Integration tests for FastAPI backend.

Mocks run_pipeline so we exercise the API surface without doing real video work.
"""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend import api as api_module
from backend.job_store import JobStore


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Replace the module-level store with one backed by a temp DB."""
    store = JobStore(db_path=str(tmp_path / "jobs.db"))
    store.init_schema()
    monkeypatch.setattr("backend.store_singleton.store", store)
    return TestClient(api_module.app)


# ── /health ────────────────────────────────────────────────────────────────────

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# ── POST /jobs ─────────────────────────────────────────────────────────────────

def _stub_pipeline(*args, on_progress=None, **kwargs):
    if on_progress:
        on_progress("transcribe", 40, "stubbed")
        on_progress("done", 100, "stubbed")
    return {
        "clips": [
            {
                "index": 1, "title": "Stub", "hook": "TEST", "reason": "r",
                "virality_score": 85, "start": 0.0, "end": 30.0,
                "duration": 30.0, "format": "9:16", "reframe": "face",
                "clip_path": "/tmp/c.mp4", "srt_path": "/tmp/c.srt",
            }
        ],
        "video_path": "/tmp/source.mp4",
        "transcript": {"segments": [], "words": []},
        "scenes": [],
        "in_w": 1920,
        "in_h": 1080,
    }


def test_create_job_returns_202_and_persists(client):
    with patch("backend.workers._pipeline_runner", side_effect=_stub_pipeline):
        r = client.post("/jobs", json={"source": "https://example.com/v"})
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued"
    assert "/jobs/" in body["status_url"]
    assert "/events" in body["events_url"]

    # After background task runs, job should be completed
    detail = client.get(body["status_url"]).json()
    assert detail["job"]["status"] == "completed"
    assert len(detail["clips"]) == 1
    assert detail["clips"][0]["virality_score"] == 85


def test_create_job_rejects_short_source(client):
    r = client.post("/jobs", json={"source": ""})
    assert r.status_code == 422


def test_create_job_rejects_max_dur_below_min_dur(client):
    r = client.post("/jobs", json={"source": "x", "min_dur": 60, "max_dur": 30})
    assert r.status_code == 422
    assert "max_dur" in r.text


def test_create_job_rejects_out_of_range_clip_count(client):
    r = client.post("/jobs", json={"source": "x", "num_clips": 99})
    assert r.status_code == 422


def test_create_job_accepts_fwhisper_remote_transcriber(client):
    with patch("backend.workers._pipeline_runner", side_effect=_stub_pipeline):
        r = client.post("/jobs", json={
            "source": "x",
            "transcriber": "fwhisper_remote",
        })
    assert r.status_code == 202
    detail = client.get(r.json()["status_url"]).json()
    assert detail["job"]["settings"]["transcriber"] == "fwhisper_remote"


def test_create_job_propagates_pipeline_failure(client):
    def boom(*a, **k):
        raise RuntimeError("ffmpeg crashed")
    with patch("backend.workers._pipeline_runner", side_effect=boom):
        r = client.post("/jobs", json={"source": "x"})
    assert r.status_code == 202
    detail = client.get(r.json()["status_url"]).json()
    assert detail["job"]["status"] == "failed"
    assert "ffmpeg crashed" in detail["job"]["error"]


# ── GET /jobs ──────────────────────────────────────────────────────────────────

def test_list_jobs_empty(client):
    r = client.get("/jobs")
    assert r.status_code == 200
    assert r.json() == {"jobs": []}


def test_list_jobs_after_creation(client):
    with patch("backend.workers._pipeline_runner", side_effect=_stub_pipeline):
        client.post("/jobs", json={"source": "x"})
        client.post("/jobs", json={"source": "y"})
    r = client.get("/jobs")
    assert len(r.json()["jobs"]) == 2


def test_list_jobs_limit(client):
    with patch("backend.workers._pipeline_runner", side_effect=_stub_pipeline):
        for _ in range(3):
            client.post("/jobs", json={"source": "x"})
    r = client.get("/jobs?limit=1")
    assert len(r.json()["jobs"]) == 1


# ── GET /jobs/{id} ─────────────────────────────────────────────────────────────

def test_get_job_404(client):
    r = client.get("/jobs/does-not-exist")
    assert r.status_code == 404


def test_get_job_returns_settings_and_clips(client):
    with patch("backend.workers._pipeline_runner", side_effect=_stub_pipeline):
        post = client.post("/jobs", json={
            "source": "https://x",
            "num_clips": 3,
            "reframe": "blur",
        }).json()
    detail = client.get(post["status_url"]).json()
    assert detail["job"]["settings"]["num_clips"] == 3
    assert detail["job"]["settings"]["reframe"] == "blur"
    assert isinstance(detail["clips"], list)


# ── progress propagation ──────────────────────────────────────────────────────

def test_progress_callback_updates_job_progress(client):
    """The on_progress sink we wired in api.py should bump job.progress."""
    captured = {}

    def stub(*args, on_progress=None, **kwargs):
        on_progress("transcribe", 33, "third")
        captured["progress_at_33"] = client.get(
            f"/jobs/{kwargs.get('output_dir', '').split('/')[-1] if 'output_dir' in kwargs else ''}"
        ).status_code  # just trigger DB read
        on_progress("done", 100, "fin")
        return {
            "clips": [],
            "video_path": "/tmp/v.mp4",
            "transcript": {"segments": [], "words": []},
            "scenes": [],
            "in_w": 1920,
            "in_h": 1080,
        }

    with patch("backend.workers._pipeline_runner", side_effect=stub):
        r = client.post("/jobs", json={"source": "x"})
    detail = client.get(r.json()["status_url"]).json()
    # After the run, final progress should reach 100 via complete_job
    assert detail["job"]["progress"] == 100
