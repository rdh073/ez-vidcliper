"""Pytest harness — path bootstrap + deterministic environment for LLM provider tests."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


@pytest.fixture(autouse=True)
def _stable_llm_defaults(monkeypatch):
    """Pin LLM/agent provider defaults so auto-selection doesn't pick up real
    Claude Code credentials when the test machine has them.

    Tests that exercise auto-selection must monkeypatch.delenv() these
    inside the test body.
    """
    if not os.environ.get("CLIPER_LLM_PROVIDER"):
        monkeypatch.setenv("CLIPER_LLM_PROVIDER", "gemini")
    if not os.environ.get("CLIPER_AGENT_RUNTIME"):
        monkeypatch.setenv("CLIPER_AGENT_RUNTIME", "stub")
