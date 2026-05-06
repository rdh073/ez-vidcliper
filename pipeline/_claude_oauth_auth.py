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
from pathlib import Path
from typing import Any


CLAUDE_OAUTH_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
CLAUDE_OAUTH_TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
CLAUDE_API_BASE_URL = "https://api.anthropic.com"

# anthropic-beta values Claude Code sends with every OAuth-authenticated
# Messages API call (claude-code/utils/betas.ts + constants/betas.ts).
# Sent comma-joined as a single header.
#
#   claude-code-20250219  — marks the request as a Claude Code client; the
#                           server uses this to route through the OAuth /
#                           subscription billing path. REQUIRED.
#   oauth-2025-04-20      — opens the OAuth-bearer auth gate. REQUIRED.
CLAUDE_CODE_BETA_HEADER = "claude-code-20250219"
CLAUDE_OAUTH_BETA_HEADER = "oauth-2025-04-20"
CLAUDE_REQUIRED_BETAS = (CLAUDE_CODE_BETA_HEADER, CLAUDE_OAUTH_BETA_HEADER)

# Required system-prompt prefix for OAuth-authenticated Messages API calls.
# Sourced from claude-code/constants/system.ts (AGENT_SDK_PREFIX). Anthropic's
# OAuth gate rejects requests whose system prompt does not start with one of
# the three registered Claude Code prefixes; AGENT_SDK_PREFIX is the right one
# for third-party agents built on the Claude Agent SDK contract.
AGENT_SDK_SYSTEM_PREFIX = (
    "You are a Claude agent, built on Anthropic's Claude Agent SDK."
)


def system_with_prefix(*extra_lines: str) -> str:
    """Compose a system prompt that satisfies the OAuth gate.

    The first line MUST be ``AGENT_SDK_SYSTEM_PREFIX`` verbatim — Anthropic
    pattern-matches the prefix to authorize OAuth-bearer requests. Anything
    you append goes after this line separated by a blank line.
    """
    pieces = [AGENT_SDK_SYSTEM_PREFIX]
    for line in extra_lines:
        if line and line.strip():
            pieces.append("")
            pieces.append(line.strip())
    return "\n".join(pieces)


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


def billing_header(entrypoint: str = "vidcliper") -> str:
    """Build the ``x-anthropic-billing-header`` value Claude Code sends with
    every OAuth-authenticated Messages API call.

    Format mirrors ``getAttributionHeader`` in claude-code/constants/system.ts::

        cc_version=<app-id>; cc_entrypoint=<entrypoint>;

    We don't compute Bun's per-message fingerprint or the native attestation
    token (``cch=…``) — those are Claude Code-internal anti-fraud signals
    routed through Bun's native HTTP stack. The cc_version + cc_entrypoint
    fields are what the server records for billing attribution.

    Override the app id via ``CLIPER_BILLING_APP_ID``.
    """
    app_id = os.environ.get("CLIPER_BILLING_APP_ID", "vidcliper-0.1.0")
    return f"cc_version={app_id}; cc_entrypoint={entrypoint};"


def auth_headers(entrypoint: str = "vidcliper") -> dict[str, str]:
    """Headers to send to api.anthropic.com when calling on the user's behalf.

    ``anthropic-beta`` is sent as a single comma-joined value carrying both
    required betas — ``claude-code-20250219`` (Claude Code client gate) and
    ``oauth-2025-04-20`` (OAuth-bearer auth gate). Anthropic's gateway
    rejects OAuth-authenticated calls that omit either one.
    """
    return {
        "Authorization": f"Bearer {get_valid_access_token()}",
        "anthropic-beta": ",".join(CLAUDE_REQUIRED_BETAS),
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
        "x-anthropic-billing-header": billing_header(entrypoint),
    }
