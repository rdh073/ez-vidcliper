"""Ollama provider — FREE local LLM via Ollama HTTP API.

Setup:

    1. Install Ollama: https://ollama.com/download
    2. Pull a model: ``ollama pull llama3.1:8b`` (or qwen2.5:7b, mistral, ...)
    3. ``CLIPER_LLM_MODEL=llama3.1:8b CLIPER_LLM_PROVIDER=ollama``

Configurable via env::

    CLIPER_OLLAMA_HOST=http://localhost:11434   # default
    CLIPER_LLM_MODEL=llama3.1:8b                # required (no sensible default)
"""
from __future__ import annotations

import os
import urllib.request
import json as _json


DEFAULT_HOST = "http://localhost:11434"


def call(prompt: str, model: str | None = None) -> str:
    host = os.environ.get("CLIPER_OLLAMA_HOST", DEFAULT_HOST).rstrip("/")
    model = model or os.environ.get("CLIPER_LLM_MODEL")
    if not model:
        raise ValueError(
            "CLIPER_LLM_MODEL must be set when using the ollama provider, "
            "e.g. CLIPER_LLM_MODEL=llama3.1:8b"
        )

    body = _json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.7},
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{host}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        payload = _json.loads(resp.read().decode("utf-8"))

    return (payload.get("response") or "").strip()
