"""Tests for the RenderOptions dataclass — the per-clip render policy bundle."""
import pytest

from pipeline.clip_renderer import RenderOptions


def test_defaults_match_documented_pipeline_behavior():
    o = RenderOptions()
    assert o.reframe == "face"
    assert o.karaoke is True
    assert o.hook_overlay is True
    assert o.tracker == "auto"
    assert o.template is None
    assert o.output_dir == "output"
    assert o.temp_dir == "temp"


def test_options_are_immutable():
    o = RenderOptions()
    with pytest.raises(Exception):  # FrozenInstanceError
        o.reframe = "blur"  # type: ignore[misc]


def test_replace_returns_new_instance():
    o = RenderOptions()
    o2 = o.replace(reframe="blur", karaoke=False)
    assert o is not o2
    assert o.reframe == "face"  # original untouched
    assert o2.reframe == "blur"
    assert o2.karaoke is False
    assert o2.hook_overlay is True  # other fields preserved


def test_replace_with_template():
    o = RenderOptions()
    tpl = {"caption_primary_color": "&H00FFFFFF"}
    o2 = o.replace(template=tpl)
    assert o2.template is tpl


def test_two_options_with_same_values_compare_equal():
    a = RenderOptions(reframe="blur", tracker="haar")
    b = RenderOptions(reframe="blur", tracker="haar")
    assert a == b


def test_options_can_be_used_as_dict_for_logging():
    """Dataclass __dict__ access is a useful debug surface — make sure it works."""
    o = RenderOptions(reframe="center", karaoke=False)
    d = o.__dict__
    assert d["reframe"] == "center"
    assert d["karaoke"] is False
