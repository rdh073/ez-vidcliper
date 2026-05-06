"""Phase 7 — thumbnails, B-roll asset model, Pexels search, overlay graph,
FCPXML export.

All tests are pure (no ffmpeg invocation). The renderer's actual ffmpeg call
is mocked to assert the right args; the filter-graph string is asserted as a
string.
"""
from __future__ import annotations

import io
import json
import os
import urllib.request
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from pipeline._fcpxml import _seconds_to_rational, export_fcpxml
from pipeline._filter_graph import build_filter_graph
from pipeline._thumbnail import extract_thumbnail
from pipeline.broll_search import (
    keywords_from_highlight,
    search_pexels_videos,
)


# ── Thumbnail extraction ──────────────────────────────────────────────────────

def test_thumbnail_calls_ffmpeg_with_seek_and_one_frame(tmp_path):
    captured: list[list[str]] = []

    def fake_run(cmd):
        captured.append(cmd)
        Path(cmd[-1]).write_bytes(b"\xff\xd8\xff fake jpeg")

    with patch("pipeline._thumbnail.run_ffmpeg", side_effect=fake_run):
        out = extract_thumbnail(
            str(tmp_path / "clip.mp4"),
            str(tmp_path / "thumb.jpg"),
            at_seconds=12.5,
        )
    assert out == str(tmp_path / "thumb.jpg")
    assert len(captured) == 1
    cmd = captured[0]
    # Seeks to 12.5
    assert cmd[cmd.index("-ss") + 1] == "12.5"
    assert "-frames:v" in cmd and cmd[cmd.index("-frames:v") + 1] == "1"
    assert cmd[-1].endswith(".jpg")


def test_thumbnail_returns_empty_on_failure(tmp_path):
    def boom(_cmd):
        raise RuntimeError("ffmpeg blew up")
    with patch("pipeline._thumbnail.run_ffmpeg", side_effect=boom):
        out = extract_thumbnail(
            str(tmp_path / "clip.mp4"), str(tmp_path / "out.jpg"), 5.0
        )
    assert out == ""


def test_thumbnail_returns_empty_when_ffmpeg_silent_no_output(tmp_path):
    """If ffmpeg exits 0 but doesn't write the file, treat as failure."""
    with patch("pipeline._thumbnail.run_ffmpeg", lambda cmd: None):
        out = extract_thumbnail(
            str(tmp_path / "clip.mp4"), str(tmp_path / "missing.jpg"), 1.0
        )
    assert out == ""


# ── B-roll asset model ────────────────────────────────────────────────────────

def _store(tmp_path: Path):
    from backend.job_store import JobStore
    s = JobStore(db_path=str(tmp_path / "vc.db"))
    s.init_schema()
    return s


def test_broll_create_and_list_round_trip(tmp_path):
    s = _store(tmp_path)
    a = s.create_broll_asset(
        name="ocean clip",
        source_type="url",
        source_url="https://example.com/v.mp4",
        duration=5.5, width=1920, height=1080,
        keywords="ocean,beach",
    )
    assert a["id"] > 0
    assert a["name"] == "ocean clip"
    listed = s.list_broll_assets()
    assert len(listed) == 1
    assert listed[0]["source_url"].endswith("v.mp4")


def test_broll_delete(tmp_path):
    s = _store(tmp_path)
    a = s.create_broll_asset(name="x", source_type="url", source_url="http://a")
    assert s.delete_broll_asset(a["id"]) is True
    assert s.delete_broll_asset(a["id"]) is False
    assert s.get_broll_asset(a["id"]) is None


def test_broll_create_requires_name(tmp_path):
    s = _store(tmp_path)
    with pytest.raises(ValueError, match="name"):
        s.create_broll_asset(source_type="url", source_url="x")


# ── Pexels search ─────────────────────────────────────────────────────────────

_PEXELS_FAKE_RESPONSE = {
    "videos": [
        {
            "id": 100,
            "duration": 12,
            "width": 1920,
            "height": 1080,
            "image": "https://img.example/100.jpg",
            "url": "https://www.pexels.com/video/100",
            "user": {"name": "Alice"},
            "video_pictures": [{"picture": "https://img.example/p100.jpg"}],
            "video_files": [
                {"file_type": "video/mp4", "height": 540, "link": "https://v/540.mp4"},
                {"file_type": "video/mp4", "height": 720, "link": "https://v/720.mp4"},
                {"file_type": "video/mp4", "height": 1080, "link": "https://v/1080.mp4"},
                {"file_type": "video/mp4", "height": 4320, "link": "https://v/4k.mp4"},
            ],
        },
    ],
}


def _fake_pexels_response(captured: dict):
    body = json.dumps(_PEXELS_FAKE_RESPONSE).encode("utf-8")

    class _Resp:
        status = 200
        def read(self): return body
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def _open(req, timeout=None):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        return _Resp()
    return _open


def test_pexels_requires_api_key(monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="PEXELS_API_KEY"):
        search_pexels_videos("ocean")


def test_pexels_returns_normalized_results(monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY", "test-key")
    captured: dict = {}
    with patch.object(
        urllib.request, "urlopen",
        side_effect=_fake_pexels_response(captured),
    ):
        out = search_pexels_videos("ocean", per_page=8, orientation="portrait")

    # Auth header set
    headers = {k.lower(): v for k, v in captured["headers"].items()}
    assert headers["authorization"] == "test-key"
    # Query encoded
    assert "query=ocean" in captured["url"]
    assert "orientation=portrait" in captured["url"]

    assert len(out) == 1
    r = out[0]
    assert r["id"] == 100
    # Preview prefers smallest mp4 ≤720p (540p here)
    assert r["preview"] == "https://v/540.mp4"
    # Download caps at 1080p (skips the 4320p file)
    assert r["download"] == "https://v/1080.mp4"
    assert r["thumbnail"] == "https://img.example/p100.jpg"
    assert r["user"] == "Alice"


def test_keywords_from_highlight_prefers_hashtags():
    h = {
        "title": "How to ship faster",
        "hashtags": ["#productivity", "shipping", "#focus"],
    }
    out = keywords_from_highlight(h)
    assert out == ["productivity", "shipping", "focus"]


def test_keywords_from_highlight_falls_back_to_title():
    h = {"title": "Mountain hiking trail"}
    assert keywords_from_highlight(h) == ["Mountain hiking trail"]


def test_keywords_from_highlight_empty():
    assert keywords_from_highlight({}) == []


# ── B-roll filter graph integration ──────────────────────────────────────────

def test_filter_graph_broll_emits_movie_overlay_with_enable(tmp_path):
    asset = tmp_path / "broll.mp4"
    asset.write_bytes(b"x")
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        broll_placements=[{
            "asset_path": str(asset),
            "start_t": 5.0, "end_t": 10.0,
            "opacity": 0.9, "scale_pct": 0.6,
        }],
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    assert "movie=" in fc
    assert "trim=duration=5.000" in fc
    assert "fade=t=in:st=5.000" in fc
    # Fade-out starts 0.3s before end: 9.7
    assert "fade=t=out:st=9.700" in fc
    assert "between(t,5.000,10.000)" in fc
    # Opacity applied via colorchannelmixer
    assert "aa=0.90" in fc


def test_filter_graph_broll_skips_when_asset_missing(tmp_path):
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        broll_placements=[{
            "asset_path": str(tmp_path / "nonexistent.mp4"),
            "start_t": 0.0, "end_t": 3.0,
        }],
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    assert "movie=" not in fc


def test_filter_graph_broll_caps_fade_for_short_window(tmp_path):
    """Fade duration shouldn't exceed dur/4 — for 0.8s windows that's 0.2s."""
    asset = tmp_path / "b.mp4"
    asset.write_bytes(b"x")
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        broll_placements=[{
            "asset_path": str(asset),
            "start_t": 1.0, "end_t": 1.8,
        }],
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    # Fade in starts at 1.0 with d=0.200
    assert "fade=t=in:st=1.000:d=0.200" in fc


def test_filter_graph_multiple_broll_placements_chain(tmp_path):
    asset = tmp_path / "b.mp4"
    asset.write_bytes(b"x")
    fc, _ = build_filter_graph(
        reframe="face",
        face_centers=[(0.0, 0.5)],
        in_w=1920, in_h=1080,
        karaoke_ass_path=None,
        hook_text=None,
        broll_placements=[
            {"asset_path": str(asset), "start_t": 1.0, "end_t": 3.0},
            {"asset_path": str(asset), "start_t": 5.0, "end_t": 7.0},
        ],
        output_path=str(tmp_path / "out.mp4"),
        temp_dir=str(tmp_path),
    )
    # Two separate movie sources
    assert fc.count("movie=") == 2
    # Each labeled brl0 / brl1
    assert "[brl0]" in fc and "[brl1]" in fc
    # And vbrl0 → vbrl1 chain
    assert "[vbrl0]" in fc and "[vbrl1]" in fc


# ── FCPXML export ────────────────────────────────────────────────────────────

def test_seconds_to_rational_quantizes_to_frame():
    # 1.0s @ 30fps = 30/30s
    assert _seconds_to_rational(1.0, 30) == "30/30s"
    # 1.5s @ 30fps = 45/30s
    assert _seconds_to_rational(1.5, 30) == "45/30s"
    # Negative clamps to 0
    assert _seconds_to_rational(-3, 30) == "0/30s"


def test_export_fcpxml_writes_well_formed_xml_with_marker_per_clip(tmp_path):
    src = tmp_path / "podcast.mp4"
    src.write_bytes(b"x")
    out_path = tmp_path / "timeline.fcpxml"
    clips = [
        {"title": "Hot take #1", "start": 12.0, "end": 38.5},
        {"title": "Punchline",  "start": 102.3, "end": 145.0},
    ]
    result = export_fcpxml(
        source_video_path=str(src),
        source_duration=600.0,
        clips=clips,
        output_path=str(out_path),
    )
    assert result == str(out_path)
    assert out_path.exists()

    tree = ET.parse(out_path)
    root = tree.getroot()
    assert root.tag == "fcpxml"
    assert root.attrib.get("version") == "1.10"

    # Source asset registered
    assets = root.findall(".//asset")
    assert len(assets) == 1
    src_uri = assets[0].attrib["src"]
    assert "podcast.mp4" in src_uri

    # One marker per clip with correct titles
    markers = root.findall(".//asset-clip/marker")
    assert len(markers) == 2
    titles = {m.attrib["value"] for m in markers}
    assert titles == {"Hot take #1", "Punchline"}


def test_export_fcpxml_returns_empty_on_invalid_path():
    """Writing to a directory that's actually a file should fail gracefully."""
    out = export_fcpxml(
        source_video_path="/dev/null",
        source_duration=10.0,
        clips=[],
        output_path="/proc/cannot-write-here.fcpxml",
    )
    assert out == ""


# ── Backend route smoke ──────────────────────────────────────────────────────

@pytest.fixture
def client(tmp_path, monkeypatch):
    """Spin up a fresh app pointed at an isolated DB + B-roll dir."""
    monkeypatch.setenv("CLIPER_BROLL_DIR", str(tmp_path / "broll"))
    from backend import app as app_mod
    from backend import store_singleton

    # Replace the store's path on the existing singleton — init_schema()
    # runs on lifespan startup which TestClient triggers.
    store_singleton.store.db_path = tmp_path / "vc.db"
    with TestClient(app_mod.app) as c:
        yield c


def test_broll_route_register_and_list(client):
    r = client.post("/broll", json={
        "name": "demo",
        "source_type": "url",
        "source_url": "https://example.com/v.mp4",
        "duration": 5.0,
    })
    assert r.status_code == 201, r.text
    asset_id = r.json()["id"]

    listed = client.get("/broll").json()["assets"]
    assert any(a["id"] == asset_id for a in listed)

    delete = client.delete(f"/broll/{asset_id}")
    assert delete.status_code == 204


def test_broll_register_requires_source(client):
    r = client.post("/broll", json={"name": "demo", "source_type": "url"})
    assert r.status_code == 422


def test_broll_upload_persists_file_under_broll_dir(client, tmp_path):
    files = {"file": ("clip.mp4", io.BytesIO(b"\x00\x00\x00fake"), "video/mp4")}
    r = client.post("/broll/upload", data={"name": "uploaded"}, files=files)
    assert r.status_code == 201, r.text
    asset = r.json()
    # File should live under the configured broll dir
    assert (tmp_path / "broll").exists()
    assert asset["source_path"].startswith(str(tmp_path / "broll"))
    assert os.path.exists(asset["source_path"])


def test_broll_pexels_search_proxies(client, monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY", "k")
    captured: dict = {}
    with patch.object(
        urllib.request, "urlopen",
        side_effect=_fake_pexels_response(captured),
    ):
        r = client.post("/broll/search/pexels", json={"query": "ocean"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["query"] == "ocean"
    assert len(body["results"]) == 1


def test_broll_pexels_search_503_without_api_key(client, monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    r = client.post("/broll/search/pexels", json={"query": "ocean"})
    assert r.status_code == 503
    assert "PEXELS_API_KEY" in r.json()["detail"]
