"""Backend-owned contracts for long-running pipeline orchestration.

The backend workers depend on this Protocol instead of importing assumptions
from the pipeline package. Tests and alternate runners can plug in anything
callable with this shape.
"""
from __future__ import annotations

from typing import Any, Callable, Optional, Protocol, runtime_checkable


# (stage, percent, message) — what run_pipeline emits at each phase boundary.
ProgressCallback = Callable[[str, int, str], None]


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
        transcriber: Optional[str] = None,
        llm_provider: Optional[str] = None,
        llm_model: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> dict[str, Any]:
        ...
