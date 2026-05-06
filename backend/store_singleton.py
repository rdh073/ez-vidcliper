"""Module-level JobStore singleton.

Routes call :func:`get_store` instead of importing ``store`` directly so that
tests can swap the implementation by reassigning ``store_singleton.store``
(or by setting it on a different attribute).
"""
from .job_store import JobStore

store = JobStore()


def get_store() -> JobStore:
    """Lazy lookup so monkeypatched replacements take effect."""
    return store
