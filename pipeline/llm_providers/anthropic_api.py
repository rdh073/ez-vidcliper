"""Anthropic Messages API provider — direct API-key auth (no OAuth).

Use this when you have an ``ANTHROPIC_API_KEY`` from console.anthropic.com.
For Pro/Max subscribers who already ran the ``claude`` CLI, prefer the
:mod:`claude_oauth` provider instead — it uses your subscription quota
instead of API-key billing.

Default model = ``claude-haiku-4-5`` (cheap, fits highlight scoring).
Override via ``CLIPER_LLM_MODEL`` or per-call ``model=`` arg.
"""
from __future__ import annotations

import json
import os
import urllib.request
from urllib.error import HTTPError


CLAUDE_API_BASE_URL = "https://api.anthropic.com"
DEFAULT_MODEL = "claude-haiku-4-5"


def call(prompt: str, model: str | None = None) -> str:
    """Send a one-shot prompt; return the assistant's text response."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "anthropic_api provider requires ANTHROPIC_API_KEY. "
            "Get one at https://console.anthropic.com — or use "
            "CLIPER_LLM_PROVIDER=claude_oauth if you already ran the "
            "`claude` CLI."
        )

    body = json.dumps({
        "model": model or os.environ.get("CLIPER_LLM_MODEL", DEFAULT_MODEL),
        "max_tokens": 4096,
        "system": (
            "You are a JSON-output assistant. When asked for an array, return "
            "ONLY valid JSON with no markdown fences and no prose."
        ),
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{CLAUDE_API_BASE_URL}/v1/messages",
        data=body,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        raise RuntimeError(f"anthropic_api call failed: HTTP {e.code} {detail}") from e

    blocks = payload.get("content") or []
    return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
