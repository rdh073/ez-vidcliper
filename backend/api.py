"""Back-compat shim for `from backend.api import app` and `from backend.api import store`.

The real composition lives in:
- backend.app          — FastAPI instance + middleware + router wiring
- backend.routes.*     — route handlers (one module per resource)
- backend.workers      — long-running job + clip workers
- backend.schemas      — Pydantic request/response models
- backend.store_singleton — shared JobStore instance
"""
from __future__ import annotations

from .app import app
from .store_singleton import store


__all__ = ["app", "store"]
