"""Tests for Phase 4 brand template CRUD + integration with caption styler."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend import api as api_module
from backend.job_store import JobStore
from pipeline.subtitle_styler import _style_block, generate_karaoke_ass


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = JobStore(db_path=str(tmp_path / "jobs.db"))
    store.init_schema()
    monkeypatch.setattr("backend.store_singleton.store", store)
    return TestClient(api_module.app), store


# ── JobStore CRUD ──────────────────────────────────────────────────────────────

def test_store_create_and_get_template(tmp_path):
    s = JobStore(db_path=str(tmp_path / "j.db"))
    s.init_schema()
    tpl = s.create_template(
        name="Hormozi", caption_primary_color="&H00FFFFFF",
        caption_font_size_pct=0.06,
    )
    assert tpl["id"] >= 1
    fetched = s.get_template(tpl["id"])
    assert fetched["name"] == "Hormozi"
    assert fetched["caption_primary_color"] == "&H00FFFFFF"
    assert fetched["caption_font_size_pct"] == 0.06


def test_store_create_template_requires_name(tmp_path):
    s = JobStore(db_path=str(tmp_path / "j.db"))
    s.init_schema()
    with pytest.raises(ValueError):
        s.create_template(caption_font_name="Arial")


def test_store_list_templates(tmp_path):
    s = JobStore(db_path=str(tmp_path / "j.db"))
    s.init_schema()
    s.create_template(name="A")
    s.create_template(name="B")
    assert {t["name"] for t in s.list_templates()} == {"A", "B"}


def test_store_update_template(tmp_path):
    s = JobStore(db_path=str(tmp_path / "j.db"))
    s.init_schema()
    tpl = s.create_template(name="orig")
    updated = s.update_template(tpl["id"], name="renamed", caption_outline_width=10)
    assert updated["name"] == "renamed"
    assert updated["caption_outline_width"] == 10


def test_store_update_template_ignores_unknown_field(tmp_path):
    s = JobStore(db_path=str(tmp_path / "j.db"))
    s.init_schema()
    tpl = s.create_template(name="orig")
    updated = s.update_template(tpl["id"], unknown_field="boom")
    assert "unknown_field" not in updated


def test_store_delete_template(tmp_path):
    s = JobStore(db_path=str(tmp_path / "j.db"))
    s.init_schema()
    tpl = s.create_template(name="x")
    assert s.delete_template(tpl["id"]) is True
    assert s.get_template(tpl["id"]) is None
    assert s.delete_template(tpl["id"]) is False


# ── API routes ─────────────────────────────────────────────────────────────────

def test_api_create_template_201(client):
    c, _ = client
    r = c.post("/brand-templates", json={"name": "Hormozi"})
    assert r.status_code == 201
    assert r.json()["name"] == "Hormozi"


def test_api_create_template_rejects_blank_name(client):
    c, _ = client
    assert c.post("/brand-templates", json={"name": ""}).status_code == 422


def test_api_create_template_validates_ranges(client):
    c, _ = client
    # caption_font_size_pct must be >0 and <0.5
    r = c.post("/brand-templates", json={"name": "x", "caption_font_size_pct": 0.6})
    assert r.status_code == 422
    r = c.post("/brand-templates", json={"name": "x", "hook_box_alpha": 1.5})
    assert r.status_code == 422


def test_api_list_templates(client):
    c, _ = client
    c.post("/brand-templates", json={"name": "A"})
    c.post("/brand-templates", json={"name": "B"})
    r = c.get("/brand-templates")
    assert {t["name"] for t in r.json()["templates"]} == {"A", "B"}


def test_api_get_template_404(client):
    c, _ = client
    assert c.get("/brand-templates/999").status_code == 404


def test_api_patch_template(client):
    c, _ = client
    tid = c.post("/brand-templates", json={"name": "x"}).json()["id"]
    r = c.patch(f"/brand-templates/{tid}", json={"name": "renamed"})
    assert r.status_code == 200
    assert r.json()["name"] == "renamed"


def test_api_patch_template_404(client):
    c, _ = client
    assert c.patch("/brand-templates/999", json={"name": "x"}).status_code == 404


def test_api_delete_template(client):
    c, _ = client
    tid = c.post("/brand-templates", json={"name": "x"}).json()["id"]
    assert c.delete(f"/brand-templates/{tid}").status_code == 204
    assert c.get(f"/brand-templates/{tid}").status_code == 404


def test_api_delete_template_404(client):
    c, _ = client
    assert c.delete("/brand-templates/999").status_code == 404


# ── Job creation honors template_id ────────────────────────────────────────────

def _stub_pipeline(*args, on_progress=None, **kwargs):
    return {
        "clips": [], "video_path": "/tmp/v.mp4",
        "transcript": {"segments": [], "words": []},
        "scenes": [], "in_w": 1920, "in_h": 1080,
    }


def test_create_job_loads_template_and_passes_to_pipeline(client):
    c, _ = client
    tid = c.post("/brand-templates", json={
        "name": "Hormozi",
        "caption_primary_color": "&H00FFFFFF",
        "caption_font_size_pct": 0.06,
    }).json()["id"]

    captured = {}
    def stub(*a, **kw):
        captured["template"] = kw.get("template")
        if kw.get("on_progress"):
            kw["on_progress"]("done", 100, "ok")
        return _stub_pipeline()

    with patch("backend.workers._pipeline_runner", side_effect=stub):
        r = c.post("/jobs", json={"source": "x", "template_id": tid})
    assert r.status_code == 202

    tpl = captured.get("template")
    assert tpl is not None
    assert tpl["caption_primary_color"] == "&H00FFFFFF"
    assert abs(tpl["caption_font_size_pct"] - 0.06) < 1e-9


def test_create_job_without_template_passes_none(client):
    c, _ = client
    captured = {}
    def stub(*a, **kw):
        captured["template"] = kw.get("template")
        return _stub_pipeline()

    with patch("backend.workers._pipeline_runner", side_effect=stub):
        c.post("/jobs", json={"source": "x"})
    assert captured["template"] is None


# ── subtitle_styler integration ────────────────────────────────────────────────

def test_style_block_applies_template_overrides():
    template = {
        "caption_font_name": "Bebas Neue",
        "caption_primary_color": "&H00FF00FF",
        "caption_font_size_pct": 0.08,
        "caption_margin_v_pct": 0.30,
        "caption_outline_width": 12,
        "caption_secondary_color": "&H00FFFFFF",
        "caption_outline_color": "&H00000000",
        "caption_shadow_color": "&H64000000",
        "hook_font_size_pct": 0.06,
        "hook_box_alpha": 0.7,
    }
    block, font_size, margin_v = _style_block(1080, 1920, template=template)
    assert "Bebas Neue" in block
    assert "&H00FF00FF" in block
    # 0.08 of 1920 = 153.6 → 154
    assert font_size == int(round(1920 * 0.08))
    # 0.30 of 1920 = 576
    assert margin_v == int(round(1920 * 0.30))
    # outline width 12
    assert ",1,12,3,2," in block


def test_style_block_default_when_no_template():
    block, fs, mv = _style_block(1080, 1920)
    assert "Arial Black" in block
    assert "&H0000FFFF" in block  # yellow primary


def test_generate_karaoke_with_template_writes_overrides(tmp_path):
    words = [{"start": 0.0, "end": 0.5, "word": "yo"}]
    out = tmp_path / "k.ass"
    generate_karaoke_ass(
        words, str(out),
        clip_start=0.0, clip_end=2.0,
        width=1080, height=1920,
        template={
            "caption_font_name": "Inter Tight",
            "caption_primary_color": "&H00FFFF00",
            "caption_secondary_color": "&H00FFFFFF",
            "caption_outline_color": "&H00000000",
            "caption_outline_width": 8,
            "caption_shadow_color": "&H64000000",
            "caption_font_size_pct": 0.07,
            "caption_margin_v_pct": 0.18,
        },
    )
    text = out.read_text()
    assert "Inter Tight" in text
    assert "&H00FFFF00" in text
