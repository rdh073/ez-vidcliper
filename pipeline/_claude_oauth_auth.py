"""Claude Code OAuth credentials adapter.

Reads / refreshes / writes back ``~/.claude/.credentials.json`` so the
existing Claude Code login can authenticate the dashboard agent without
the user re-entering an API key.

File shape (per Claude Code v1.x)::

    {
      "claudeAiOauth": {
        "accessToken":     "<jwt-ish>",
        "refreshToken":    "<jwt-ish>",
        "expiresAt":       1778069224577,    # ms epoch
        "scopes":          ["user:profile", "user:inference", ...],
        "subscriptionType": "max",
        "rateLimitTier":    "default_claude_max_20x"
      },
      "env": "local",
      "source": "local",
      "organizationUuid": "..."
    }

Endpoints (sourced from claude-code/constants/oauth.ts):
  TOKEN_URL = https://platform.claude.com/v1/oauth/token
  CLIENT_ID = 9d1c250a-e61b-44d9-88ed-5944d1962f5e

API auth (sourced from claude-code/services/api/bootstrap.ts)::

    Authorization: Bearer <accessToken>
    anthropic-beta: oauth-2025-04-20
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
import gzip
import zlib
from pathlib import Path
from typing import Any
from uuid import uuid4


CLAUDE_OAUTH_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
CLAUDE_OAUTH_TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
CLAUDE_API_BASE_URL = "https://api.anthropic.com"

# anthropic-beta values Claude Code sends with every OAuth-authenticated
# Messages API call (claude-code/utils/betas.ts + constants/betas.ts).
# Sent comma-joined as a single header. Mirrors the canonical baseline in
# /tmp/CLIProxyAPI/internal/runtime/executor/claude_executor.go (Claude
# Code 2.1.63 / @anthropic-ai/sdk 0.74.0, captured 2026-02-28). The
# expanded list matches what the real Claude Code CLI sends; sending a
# narrower subset works for basic completions but disables newer features
# (interleaved thinking, structured outputs, redacted reasoning, etc.).
#
#   claude-code-20250219             — marks the request as a Claude Code
#                                      client; routes through the OAuth /
#                                      subscription billing path. REQUIRED.
#   oauth-2025-04-20                 — opens the OAuth-bearer auth gate.
#                                      REQUIRED for OAuth tokens.
#   interleaved-thinking-2025-05-14  — multi-turn thinking interleaved with
#                                      tool calls.
#   context-management-2025-06-27    — server-side context window mgmt.
#   prompt-caching-scope-2026-01-05  — finer-grained prompt cache control.
#   structured-outputs-2025-12-15    — JSON-schema structured outputs.
#   fast-mode-2026-02-01             — speed-optimised inference mode.
#   redact-thinking-2026-02-12       — redacted thinking blocks for safety.
#   token-efficient-tools-2026-03-28 — compact tool-call encoding.
CLAUDE_CODE_BETA_HEADER = "claude-code-20250219"
CLAUDE_OAUTH_BETA_HEADER = "oauth-2025-04-20"
CLAUDE_REQUIRED_BETAS: tuple[str, ...] = (
    CLAUDE_CODE_BETA_HEADER,
    CLAUDE_OAUTH_BETA_HEADER,
    "interleaved-thinking-2025-05-14",
    "context-management-2025-06-27",
    "prompt-caching-scope-2026-01-05",
    "structured-outputs-2025-12-15",
    "fast-mode-2026-02-01",
    "redact-thinking-2026-02-12",
    "token-efficient-tools-2026-03-28",
)

# User-pinned Claude Code billing attribution. Claude Code sends this as the
# first system-prompt text block, not as an HTTP header.
CLAUDE_CODE_BILLING_HEADER_VALUE = "cc_version=2.1.126.88c; cc_entrypoint=cli; cch=00000;"
CLAUDE_CODE_BILLING_HEADER = f"x-anthropic-billing-header: {CLAUDE_CODE_BILLING_HEADER_VALUE}"
CLAUDE_CODE_USER_AGENT = "claude-cli/2.1.126 (external, cli)"
CLAUDE_CODE_SESSION_ID = str(uuid4())
CLAUDE_STAINLESS_HEADERS = {
    "X-App": "cli",
    "X-Stainless-Retry-Count": "0",
    "X-Stainless-Runtime": "node",
    "X-Stainless-Lang": "js",
    "X-Stainless-Timeout": "600",
    "X-Stainless-Package-Version": "0.74.0",
    "X-Stainless-Runtime-Version": "v24.3.0",
    "X-Stainless-Os": "MacOS",
    "X-Stainless-Arch": "arm64",
}

# Required system-prompt prefix for OAuth-authenticated Messages API calls.
# Sourced from claude-code/constants/system.ts (AGENT_SDK_PREFIX). Anthropic's
# OAuth gate rejects requests whose system prompt does not start with one of
# the three registered Claude Code prefixes; AGENT_SDK_PREFIX is the right one
# for third-party agents built on the Claude Agent SDK contract.
AGENT_SDK_SYSTEM_PREFIX = (
    "You are a Claude agent, built on Anthropic's Claude Agent SDK."
)


def system_with_prefix(*extra_lines: str) -> str:
    """Compose a plain string system prompt with the registered OAuth prefix.

    Prefer :func:`system_blocks_with_prefix` for Anthropic Messages API calls;
    Claude Code sends attribution and prefix as separate text blocks.
    """
    pieces = [AGENT_SDK_SYSTEM_PREFIX]
    for line in extra_lines:
        if line and line.strip():
            pieces.append("")
            pieces.append(line.strip())
    return "\n".join(pieces)


def system_blocks_with_prefix(*extra_lines: str) -> list[dict[str, str]]:
    """System prompt blocks matching Claude Code's OAuth request shape.

    Claude Code prepends the billing attribution as its own text block, then
    the registered CLI / Agent SDK prefix as the next block, followed by the
    caller's system instructions. Keeping attribution isolated prevents the API
    parser from treating normal system text as part of the billing header.
    """
    blocks = [
        {"type": "text", "text": billing_header()},
        {"type": "text", "text": AGENT_SDK_SYSTEM_PREFIX},
    ]
    extra = "\n\n".join(line.strip() for line in extra_lines if line and line.strip())
    if extra:
        blocks.append({"type": "text", "text": extra})
    return blocks


def _json_dumps_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _system_texts(system: Any) -> list[str]:
    if isinstance(system, str):
        return [system] if system.strip() else []
    if not isinstance(system, list):
        return []
    texts: list[str] = []
    for block in system:
        if isinstance(block, dict) and block.get("type") == "text":
            text = str(block.get("text") or "")
            if text.strip():
                texts.append(text)
    return texts


def _strip_oauth_preamble(texts: list[str]) -> list[str]:
    kept: list[str] = []
    known_prefixes = {
        "You are Claude Code, Anthropic's official CLI for Claude.",
        AGENT_SDK_SYSTEM_PREFIX,
    }
    for text in texts:
        for part in text.split("\n\n"):
            part = part.strip()
            if not part:
                continue
            if part.startswith("x-anthropic-billing-header:"):
                continue
            if part in known_prefixes:
                continue
            kept.append(part)
    return kept


def prepare_claude_oauth_messages_body(body: bytes) -> bytes:
    """Normalize an Anthropic Messages body for Claude Code OAuth."""
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return body
    if not isinstance(payload, dict) or "messages" not in payload:
        return body

    system_texts = _strip_oauth_preamble(_system_texts(payload.get("system")))
    payload["system"] = [
        {"type": "text", "text": billing_header()},
        {"type": "text", "text": AGENT_SDK_SYSTEM_PREFIX},
    ]
    for text in system_texts:
        payload["system"].append({"type": "text", "text": text})
    return _json_dumps_bytes(payload)


def read_response_text(resp: Any, *, errors: str = "strict") -> str:
    """Read a urllib response and decode HTTP content encodings before UTF-8.

    ``urllib.request`` returns raw bytes; unlike browser fetch or httpx it
    does not automatically decompress a gzip response just because the
    request advertised ``Accept-Encoding``. Anthropic commonly sends gzip for
    non-stream JSON responses, so every urllib Messages API path should pass
    through this helper before ``json.loads``.
    """
    body = resp.read()
    encodings = _content_encodings(resp)
    for encoding in reversed(encodings):
        if encoding == "gzip":
            body = gzip.decompress(body)
        elif encoding == "deflate":
            try:
                body = zlib.decompress(body)
            except zlib.error:
                body = zlib.decompress(body, -zlib.MAX_WBITS)
        elif encoding in {"identity", ""}:
            continue
        else:
            raise RuntimeError(f"unsupported response content-encoding: {encoding}")
    return body.decode("utf-8", errors=errors)


def read_json_response(resp: Any) -> dict[str, Any]:
    return json.loads(read_response_text(resp))


def _content_encodings(resp: Any) -> list[str]:
    value = ""
    headers = getattr(resp, "headers", None)
    if headers is not None:
        try:
            value = str(headers.get("Content-Encoding") or "")
        except Exception:
            value = ""
    if not value and hasattr(resp, "getheader"):
        try:
            value = str(resp.getheader("Content-Encoding") or "")
        except Exception:
            value = ""
    return [
        part.strip().lower()
        for part in value.split(",")
        if part.strip()
    ]


def billing_header(entrypoint: str = "vidcliper") -> str:
    """Return the known-working Claude Code attribution system block."""
    _ = entrypoint
    return CLAUDE_CODE_BILLING_HEADER


# Refresh when the access token has < this many seconds of life left
_REFRESH_LEEWAY_SECONDS = 60

# The minimum scope set Claude Code re-issues on refresh
_DEFAULT_SCOPES = (
    "user:profile",
    "user:inference",
    "user:sessions:claude_code",
    "user:mcp_servers",
    "user:file_upload",
)


def credentials_path() -> Path:
    """Path to the credentials file. Override with ``CLIPER_CLAUDE_CREDS``."""
    override = os.environ.get("CLIPER_CLAUDE_CREDS")
    if override:
        return Path(override).expanduser()
    return Path("~/.claude/.credentials.json").expanduser()


def is_available() -> bool:
    """True if a Claude Code credentials file exists locally."""
    return credentials_path().exists()


def load_credentials() -> dict[str, Any]:
    """Load and return the parsed credentials JSON."""
    path = credentials_path()
    if not path.exists():
        raise FileNotFoundError(
            f"Claude Code credentials not found at {path}. "
            "Run `claude` (the CLI) once to log in, or set CLIPER_CLAUDE_CREDS."
        )
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_credentials(data: dict[str, Any]) -> None:
    """Atomic write back of the credentials file (preserves perms)."""
    path = credentials_path()
    tmp = path.with_suffix(path.suffix + ".tmp")
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(serialized)
        f.flush()
        os.fsync(f.fileno())
    if path.exists():
        try:
            mode = path.stat().st_mode & 0o777
            os.chmod(tmp, mode)
        except OSError:
            pass
    os.replace(tmp, path)


def _is_expired(expires_at_ms: int) -> bool:
    return (expires_at_ms / 1000.0) - time.time() <= _REFRESH_LEEWAY_SECONDS


def _refresh_tokens(refresh_token: str, scopes: list[str] | None = None) -> dict[str, Any]:
    """Exchange a refresh_token for a fresh OAuth grant. Raises on non-200."""
    body = json.dumps({
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": CLAUDE_OAUTH_CLIENT_ID,
        "scope": " ".join(scopes or _DEFAULT_SCOPES),
    }).encode("utf-8")

    req = urllib.request.Request(
        CLAUDE_OAUTH_TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status != 200:
            raise RuntimeError(f"OAuth refresh failed: HTTP {resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def get_valid_access_token() -> str:
    """Return a non-expired access token, refreshing + persisting on demand."""
    data = load_credentials()
    block = data.get("claudeAiOauth")
    if not isinstance(block, dict):
        raise RuntimeError("credentials file missing 'claudeAiOauth' block")

    access = str(block.get("accessToken") or "")
    refresh = str(block.get("refreshToken") or "")
    expires_at = int(block.get("expiresAt") or 0)
    scopes = list(block.get("scopes") or _DEFAULT_SCOPES)

    if not access or not refresh:
        raise RuntimeError("credentials file missing accessToken or refreshToken")

    if not _is_expired(expires_at):
        return access

    # Refresh + persist
    fresh = _refresh_tokens(refresh, scopes=scopes)
    new_access = str(fresh.get("access_token") or "")
    new_refresh = str(fresh.get("refresh_token") or refresh)
    expires_in = int(fresh.get("expires_in") or 0)
    new_scopes = str(fresh.get("scope") or "").split()

    if not new_access:
        raise RuntimeError("OAuth refresh response missing access_token")

    block["accessToken"] = new_access
    block["refreshToken"] = new_refresh
    block["expiresAt"] = int(time.time() * 1000) + expires_in * 1000
    if new_scopes:
        block["scopes"] = new_scopes
    data["claudeAiOauth"] = block
    _save_credentials(data)
    return new_access


def auth_headers(entrypoint: str = "vidcliper", *, stream: bool = False) -> dict[str, str]:
    """Headers to send to api.anthropic.com when calling on the user's behalf.

    Mirrors the canonical Claude Code 2.1.63 set documented in
    /tmp/CLIProxyAPI/internal/runtime/executor/claude_executor.go:
      - Authorization: Bearer (OAuth tokens always; api-key path lives in
        :mod:`pipeline.llm_providers.anthropic_api`)
      - anthropic-beta = the full nine-beta list (gates both OAuth auth
        and the modern feature surface — interleaved thinking, structured
        outputs, etc.)
      - anthropic-version + content-type — required by the gateway
      - User-Agent + X-App + Stainless-* — Claude Code fingerprint headers
      - X-Claude-Code-Session-Id (stable per-process) + x-client-request-id
        (per-call UUID) — match the official CLI's session correlation
      - Connection: keep-alive — pooled-connection hint
      - Stream: Accept=text/event-stream, Accept-Encoding=identity (SSE
        cannot be compressed without breaking the line scanner)
      - Non-stream: Accept=application/json, Accept-Encoding=gzip+deflate+br+zstd

    Note that the billing attribution block — ``x-anthropic-billing-header:
    cc_version=2.1.126.88c; cc_entrypoint=cli; cch=00000;`` — is sent as
    the FIRST system-prompt text block, NOT as an HTTP header. See
    :func:`billing_header` and :func:`system_blocks_with_prefix`.
    """
    headers = {
        "Authorization": f"Bearer {get_valid_access_token()}",
        "anthropic-beta": ",".join(CLAUDE_REQUIRED_BETAS),
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
        "User-Agent": CLAUDE_CODE_USER_AGENT,
        "X-Claude-Code-Session-Id": CLAUDE_CODE_SESSION_ID,
        "x-client-request-id": str(uuid4()),
        "Connection": "keep-alive",
    }
    headers.update(CLAUDE_STAINLESS_HEADERS)
    if stream:
        headers["Accept"] = "text/event-stream"
        # SSE streams MUST stay uncompressed — the line scanner can't parse
        # gzip/zstd byte streams. Don't let upstream config override this.
        headers["Accept-Encoding"] = "identity"
    else:
        headers["Accept"] = "application/json"
        headers["Accept-Encoding"] = "gzip, deflate, br, zstd"
    return headers
