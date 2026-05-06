"""Protocol declarations for pipeline-side dependency inversion.

Modules that orchestrate the pipeline (backend workers, future Celery tasks,
etc.) should depend on these Protocols, not the concrete implementations in
``main.py``. That way an alternate runner (test stub, distributed worker, dry-run)
plugs in without import-graph surgery.
"""
from __future__ import annotations

from typing import Any, Callable, Optional, Protocol, runtime_checkable


# (stage, percent, message) — what run_pipeline emits at each phase boundary.
ProgressCallback = Callable[[str, int, str], None]


@runtime_checkable
class Transcriber(Protocol):
    """Anything that turns an audio file into segments + word-level timestamps.

    Returned shape::

        {
            "segments": [{"start": float, "end": float, "text": str}, ...],
            "words":    [{"start": float, "end": float, "word": str}, ...],
        }

    Word timestamps are required for karaoke captions; a transcriber that can't
    provide them should return ``"words": []`` and accept that karaoke will be
    silently disabled.
    """

    def __call__(self, audio_path: str) -> dict[str, list[dict]]:
        ...


@runtime_checkable
class HighlightDetector(Protocol):
    """Anything that picks N highlights from a transcript.

    Must return a list of highlight dicts sorted by ``overall_score`` desc, with
    at minimum ``start, end, title, hook, reason, overall_score, virality_score``.
    See ``pipeline/highlight_detector.py`` for the full output schema.
    """

    def __call__(
        self,
        segments: list[dict],
        num_clips: int = 5,
        min_dur: int = 30,
        max_dur: int = 60,
        user_prompt: str | None = None,
    ) -> list[dict[str, Any]]:
        ...


@runtime_checkable
class PipelineRunner(Protocol):
    """Anything callable like ``main.run_pipeline_with_context``.

    The contract: take pipeline knobs as keyword args, optionally accept an
    ``on_progress`` callback, and return a dict with at least these keys::

        {
            "clips":       list[dict],
            "video_path":  str,
            "transcript":  {"segments": list, "words": list},
            "scenes":      list,
            "in_w":        int,
            "in_h":        int,
        }
    """

    def __call__(
        self,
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
        on_progress: Optional[ProgressCallback] = None,
    ) -> dict[str, Any]:
        ...
