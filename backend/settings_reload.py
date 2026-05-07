"""Cache invalidation after hot-reloadable settings changes."""
from __future__ import annotations


def bust_settings_caches() -> None:
    """Clear in-process caches that depend on env-backed settings."""
    try:
        from .routes.agent import clear_provider_model_cache
        clear_provider_model_cache()
    except Exception:
        pass

    try:
        from .agent.runtime import reset_runtime
        reset_runtime()
    except Exception:
        pass
