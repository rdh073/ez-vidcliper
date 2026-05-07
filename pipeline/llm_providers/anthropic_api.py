"""Anthropic Messages API provider — direct API-key auth (no OAuth).

Use this when you have an ``ANTHROPIC_API_KEY`` from console.anthropic.com.
For Pro/Max subscribers who already ran the ``claude`` CLI, prefer the
:mod:`claude_oauth` provider instead — it uses your subscription quota
instead of API-key billing.

Default model = ``claude-haiku-4-5`` (cheap, fits highlight scoring).
Override via ``CLIPER_LLM_MODEL`` or per-call ``model=`` arg.

Headers mirror the canonical Claude Code 2.1.63 set documented in
/tmp/CLIProxyAPI/internal/runtime/executor/claude_executor.go (the
`useAPIKey` branch). Differences from the OAuth path:

  - ``x-api-key`` instead of ``Authorization: Bearer`` (required when
    base URL is api.anthropic.com).
  - ``anthropic-dangerous-direct-browser-access: true`` is sent on the
    API-key path; the real Claude Code CLI does NOT send it on OAuth.
  - The ``oauth-2025-04-20`` beta is omitted (only meaningful on the
    OAuth-bearer auth gate).
"""
from __future__ import annotations

import json
import os
import urllib.request
from urllib.error import HTTPError
from uuid import uuid4

from .._claude_oauth_auth import (
    CLAUDE_CODE_BETA_HEADER,
    CLAUDE_CODE_SESSION_ID,
    CLAUDE_CODE_USER_AGENT,
    CLAUDE_STAINLESS_HEADERS,
    read_json_response,
    read_response_text,
)


CLAUDE_API_BASE_URL = "https://api.anthropic.com"
DEFAULT_MODEL = "claude-haiku-4-5"

# Same modern-feature beta set as the OAuth path, minus oauth-2025-04-20
# (which only opens the OAuth auth gate; meaningless under x-api-key).
_API_KEY_BETAS: tuple[str, ...] = (
    CLAUDE_CODE_BETA_HEADER,
    "interleaved-thinking-2025-05-14",
    "context-management-2025-06-27",
    "prompt-caching-scope-2026-01-05",
    "structured-outputs-2025-12-15",
    "fast-mode-2026-02-01",
    "redact-thinking-2026-02-12",
    "token-efficient-tools-2026-03-28",
)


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

    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "anthropic-beta": ",".join(_API_KEY_BETAS),
        # Real Claude Code CLI never sets this on OAuth, but it IS the
        # API-key code path's flag for direct-browser / non-cli callers.
        # CLIProxyAPI sets it specifically when useAPIKey is true.
        "anthropic-dangerous-direct-browser-access": "true",
        "content-type": "application/json",
        "Accept": "application/json",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Connection": "keep-alive",
        "User-Agent": CLAUDE_CODE_USER_AGENT,
        "X-App": "cli",
        "X-Claude-Code-Session-Id": CLAUDE_CODE_SESSION_ID,
        "x-client-request-id": str(uuid4()),
    }
    headers.update(CLAUDE_STAINLESS_HEADERS)

    req = urllib.request.Request(
        f"{CLAUDE_API_BASE_URL}/v1/messages?beta=true",
        data=body,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = read_json_response(resp)
    except HTTPError as e:
        detail = ""
        try:
            detail = read_response_text(e, errors="ignore")
        except Exception:
            pass
        raise RuntimeError(f"anthropic_api call failed: HTTP {e.code} {detail}") from e

    blocks = payload.get("content") or []
    return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
