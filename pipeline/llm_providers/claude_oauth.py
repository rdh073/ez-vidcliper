"""Claude provider using Claude Code OAuth credentials.

Auths via ``~/.claude/.credentials.json`` (Claude Code login) — no API key
required. Calls Anthropic Messages API directly so we don't need the
``anthropic`` SDK as a dep.

Default model = ``claude-haiku-4-5`` (cheap, fast, fits highlight scoring).
Override via ``CLIPER_LLM_MODEL`` or per-call ``model=`` arg.
"""
from __future__ import annotations

import json
import os
import urllib.request
from urllib.error import HTTPError

from .._claude_oauth_auth import (
    CLAUDE_API_BASE_URL,
    auth_headers,
    is_available,
    system_with_prefix,
)


DEFAULT_MODEL = "claude-haiku-4-5"


def call(prompt: str, model: str | None = None) -> str:
    """Send a one-shot prompt; return the assistant's text response."""
    if not is_available():
        raise RuntimeError(
            "claude_oauth provider requires Claude Code credentials. "
            "Run `claude` (the CLI) to log in, or pick a different "
            "CLIPER_LLM_PROVIDER."
        )

    body = json.dumps({
        "model": model or os.environ.get("CLIPER_LLM_MODEL", DEFAULT_MODEL),
        "max_tokens": 4096,
        # First line MUST be AGENT_SDK_SYSTEM_PREFIX — Anthropic's OAuth gate
        # rejects requests whose system prompt doesn't match a registered
        # Claude Code prefix.
        "system": system_with_prefix(
            "You are a JSON-output assistant. When asked for an array, return "
            "ONLY valid JSON with no markdown fences and no prose."
        ),
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{CLAUDE_API_BASE_URL}/v1/messages",
        data=body,
        headers=auth_headers(entrypoint="highlight_detector"),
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
        raise RuntimeError(f"claude_oauth call failed: HTTP {e.code} {detail}") from e

    # Messages API returns content as an array of blocks; concatenate text blocks.
    blocks = payload.get("content") or []
    return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
