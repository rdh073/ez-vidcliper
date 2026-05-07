"""Tests for backend.contracts — the worker boundary around the pipeline."""
from typing import Any, Optional

from backend.contracts import PipelineRunner, ProgressCallback


def _ctx_shape() -> dict[str, Any]:
    return {
        "clips": [], "video_path": "/tmp/v.mp4",
        "transcript": {"segments": [], "words": []},
        "scenes": [], "in_w": 1920, "in_h": 1080,
    }


def test_real_runner_satisfies_protocol():
    """The actual main.run_pipeline_with_context must be a valid PipelineRunner."""
    from main import run_pipeline_with_context

    # runtime_checkable lets us check at runtime — it doesn't validate signature
    # but at least confirms callability.
    assert isinstance(run_pipeline_with_context, PipelineRunner)


def test_minimal_stub_satisfies_protocol():
    def stub(
        *,
        source: str,
        num_clips: int = 5,
        min_dur: int = 30,
        max_dur: int = 180,
        reframe: str = "face",
        aspect_ratio: str = "9:16",
        karaoke: bool = True,
        hook_overlay: bool = True,
        tracker: str = "auto",
        template: Optional[dict] = None,
        output_dir: str = "output",
        temp_dir: str = "temp",
        user_prompt: Optional[str] = None,
        transcriber: Optional[str] = None,
        llm_provider: Optional[str] = None,
        llm_model: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> dict[str, Any]:
        return _ctx_shape()

    assert isinstance(stub, PipelineRunner)


def test_progress_callback_alias_is_compatible():
    """A real-looking progress sink is a valid ProgressCallback."""
    sink: ProgressCallback = lambda stage, pct, msg: None  # noqa: E731
    sink("transcribe", 40, "ok")  # smoke test


def test_workers_default_runner_is_real_pipeline():
    """Sanity: backend.workers picks up the real implementation by default."""
    from backend.workers import get_pipeline_runner
    from main import run_pipeline_with_context

    assert get_pipeline_runner() is run_pipeline_with_context


def test_workers_set_pipeline_runner_swaps_implementation():
    from backend import workers

    original = workers.get_pipeline_runner()

    def fake_runner(*, source, **kw):
        return _ctx_shape()

    try:
        workers.set_pipeline_runner(fake_runner)
        assert workers.get_pipeline_runner() is fake_runner
    finally:
        workers.set_pipeline_runner(original)
