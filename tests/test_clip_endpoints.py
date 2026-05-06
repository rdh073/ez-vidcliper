"""Tests for Phase 3 clip review endpoints (PATCH, reaction, rerender)."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend import api as api_module
from backend.job_store import JobStore


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = JobStore(db_path=str(tmp_path / "jobs.db"))
    store.init_schema()
    monkeypatch.setattr("backend.store_singleton.store", store)
    yield TestClient(api_module.app), store


def _seed_completed_job(store, job_id="job1"):
    """Insert a completed job with one clip and persisted context."""
    store.create_job(job_id, "https://example.com", {
        "num_clips": 2, "min_dur": 30, "max_dur": 60,
        "reframe": "face", "karaoke": True, "hook_overlay": True,
        "output_dir": "output/test", "temp_dir": "temp/test",
    })
    store.save_job_context(
        job_id,
        video_path="/tmp/source.mp4",
        transcript={"segments": [], "words": []},
        scenes=[],
        in_w=1920, in_h=1080,
    )
    store.complete_job(job_id, [
        {
            "index": 1, "title": "Killer Hook", "hook": "WATCH THIS",
            "reason": "amazing punchline", "virality_score": 90,
            "start": 10.0, "end": 40.0, "duration": 30.0,
            "format": "9:16", "reframe": "face",
            "clip_path": "/tmp/c1.mp4", "srt_path": "/tmp/c1.srt",
        },
        {
            "index": 2, "title": "Backup", "hook": "ALSO GOOD",
            "reason": "solid", "virality_score": 70,
            "start": 60.0, "end": 90.0, "duration": 30.0,
            "format": "9:16", "reframe": "face",
            "clip_path": "/tmp/c2.mp4", "srt_path": "/tmp/c2.srt",
        },
    ])
    return store.get_clips(job_id, sort="chrono")


# ── GET /clips/{id} ────────────────────────────────────────────────────────────

def test_get_clip_returns_metadata(client):
    c, store = client
    clips = _seed_completed_job(store)
    r = c.get(f"/clips/{clips[0]['id']}")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Killer Hook"
    assert body["virality_score"] == 90


def test_get_clip_404(client):
    c, _ = client
    assert c.get("/clips/9999").status_code == 404


# ── PATCH /clips/{id} ──────────────────────────────────────────────────────────

def test_patch_clip_updates_title_and_hook(client):
    c, store = client
    clips = _seed_completed_job(store)
    r = c.patch(f"/clips/{clips[0]['id']}", json={"title": "New", "hook": "NEW HOOK"})
    assert r.status_code == 200
    assert r.json()["title"] == "New"
    assert r.json()["hook"] == "NEW HOOK"


def test_patch_clip_updates_times_and_recomputes_duration(client):
    c, store = client
    clips = _seed_completed_job(store)
    r = c.patch(f"/clips/{clips[0]['id']}", json={"start": 5.0, "end": 25.0})
    assert r.status_code == 200
    assert r.json()["duration"] == 20.0


def test_patch_clip_rejects_invalid_window(client):
    c, store = client
    clips = _seed_completed_job(store)
    r = c.patch(f"/clips/{clips[0]['id']}", json={"start": 50.0, "end": 40.0})
    assert r.status_code == 422


def test_patch_clip_404(client):
    c, _ = client
    assert c.patch("/clips/9999", json={"title": "x"}).status_code == 404


def test_patch_empty_body_is_noop(client):
    c, store = client
    clips = _seed_completed_job(store)
    before = clips[0]["title"]
    r = c.patch(f"/clips/{clips[0]['id']}", json={})
    assert r.status_code == 200
    assert r.json()["title"] == before


def test_patch_score_validates_range(client):
    c, store = client
    clips = _seed_completed_job(store)
    assert c.patch(f"/clips/{clips[0]['id']}", json={"virality_score": 150}).status_code == 422
    assert c.patch(f"/clips/{clips[0]['id']}", json={"virality_score": -1}).status_code == 422


# ── POST /clips/{id}/reaction ──────────────────────────────────────────────────

def test_reaction_like(client):
    c, store = client
    clips = _seed_completed_job(store)
    r = c.post(f"/clips/{clips[0]['id']}/reaction", json={"liked": True})
    assert r.status_code == 200
    assert r.json()["liked"] == 1


def test_reaction_dislike(client):
    c, store = client
    clips = _seed_completed_job(store)
    r = c.post(f"/clips/{clips[0]['id']}/reaction", json={"liked": False})
    assert r.status_code == 200
    assert r.json()["liked"] == 0


def test_reaction_clear(client):
    c, store = client
    clips = _seed_completed_job(store)
    c.post(f"/clips/{clips[0]['id']}/reaction", json={"liked": True})
    r = c.post(f"/clips/{clips[0]['id']}/reaction", json={"liked": None})
    assert r.json()["liked"] is None


def test_reaction_404(client):
    c, _ = client
    assert c.post("/clips/9999/reaction", json={"liked": True}).status_code == 404


# ── POST /clips/{id}/rerender ──────────────────────────────────────────────────

def test_rerender_returns_202_and_updates_clip(client):
    c, store = client
    clips = _seed_completed_job(store)

    def fake_render(**kwargs):
        h = kwargs["highlight"]
        opts = kwargs["options"]
        return {
            "index": kwargs["index"],
            "title": h["title"], "hook": h["hook"], "reason": h.get("reason", ""),
            "virality_score": h.get("overall_score", 0),
            "overall_score": h.get("overall_score", 0),
            "start": kwargs["start"], "end": kwargs["end"],
            "duration": kwargs["end"] - kwargs["start"],
            "format": "9:16", "reframe": opts.reframe,
            "clip_path": "/tmp/rerender.mp4",
            "srt_path": "/tmp/rerender.srt",
        }

    with patch("pipeline.clip_renderer.render_clip", side_effect=fake_render):
        r = c.post(f"/clips/{clips[0]['id']}/rerender")
    assert r.status_code == 202

    refreshed = c.get(f"/clips/{clips[0]['id']}").json()
    assert refreshed["clip_path"] == "/tmp/rerender.mp4"


def test_rerender_404_when_clip_missing(client):
    c, _ = client
    assert c.post("/clips/9999/rerender").status_code == 404


def test_rerender_409_when_no_persisted_context(client):
    c, store = client
    # Create job without saving context
    store.create_job("nocontext", "x", {})
    store.complete_job("nocontext", [
        {"index": 1, "title": "x", "start": 0, "end": 5, "duration": 5}
    ])
    clip = store.get_clips("nocontext")[0]
    r = c.post(f"/clips/{clip['id']}/rerender")
    assert r.status_code == 409


# ── sort param on GET /jobs/{id} ───────────────────────────────────────────────

def test_get_job_sort_chrono(client):
    c, store = client
    _seed_completed_job(store)
    detail = c.get("/jobs/job1?sort=chrono").json()
    assert [cl["clip_index"] for cl in detail["clips"]] == [1, 2]


def test_get_job_sort_score(client):
    c, store = client
    _seed_completed_job(store)
    detail = c.get("/jobs/job1?sort=score").json()
    # Both same start=10/60, score order: 90 then 70
    assert [cl["virality_score"] for cl in detail["clips"]] == [90, 70]


def test_get_job_sort_invalid_value_422(client):
    c, store = client
    _seed_completed_job(store)
    r = c.get("/jobs/job1?sort=banana")
    assert r.status_code == 422


# ── GET /clips/{id}/file ───────────────────────────────────────────────────────

def test_stream_clip_file_404_for_unknown_clip(client):
    c, _ = client
    assert c.get("/clips/9999/file").status_code == 404


def test_stream_clip_mp4_streams_bytes(client, tmp_path):
    c, store = client
    mp4 = tmp_path / "test.mp4"
    mp4.write_bytes(b"\x00\x00\x00 ftyp" + b"x" * 64)

    store.create_job("j1", "x", {})
    store.complete_job("j1", [{
        "index": 1, "title": "T", "start": 0, "end": 5, "duration": 5,
        "clip_path": str(mp4), "srt_path": "",
    }])
    cid = store.get_clips("j1")[0]["id"]

    r = c.get(f"/clips/{cid}/file?kind=mp4")
    assert r.status_code == 200
    assert r.headers["content-type"] == "video/mp4"
    assert b"ftyp" in r.content


def test_stream_clip_srt_streams_text(client, tmp_path):
    c, store = client
    srt = tmp_path / "t.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n")

    store.create_job("j1", "x", {})
    store.complete_job("j1", [{
        "index": 1, "title": "T", "start": 0, "end": 5, "duration": 5,
        "clip_path": "", "srt_path": str(srt),
    }])
    cid = store.get_clips("j1")[0]["id"]

    r = c.get(f"/clips/{cid}/file?kind=srt")
    assert r.status_code == 200
    assert b"hello" in r.content


def test_stream_clip_404_when_path_missing_on_disk(client):
    c, store = client
    store.create_job("j1", "x", {})
    store.complete_job("j1", [{
        "index": 1, "title": "T", "start": 0, "end": 5, "duration": 5,
        "clip_path": "/does/not/exist.mp4", "srt_path": "",
    }])
    cid = store.get_clips("j1")[0]["id"]
    r = c.get(f"/clips/{cid}/file?kind=mp4")
    assert r.status_code == 404


def test_stream_clip_invalid_kind_422(client):
    c, store = client
    _seed_completed_job(store)
    cid = store.get_clips("job1")[0]["id"]
    r = c.get(f"/clips/{cid}/file?kind=avi")
    assert r.status_code == 422
