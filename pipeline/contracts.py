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
