#!/usr/bin/env python3
"""Regression check: pydantic-ai's AnthropicProvider carries Claude Code OAuth.

This is the canonical proof that the LiveAgentRuntime claude_oauth path —
which was migrated off a hand-rolled httpx Messages API streamer onto
pydantic-ai's Agent — still talks to Anthropic correctly with our OAuth
bearer + Claude Code beta gate headers.

Run before AND after touching anything in:

  - backend/agent/runtime.py LiveAgentRuntime
  - pipeline/_claude_oauth_auth.py (auth_headers / system block format)
  - the pydantic-ai dependency (its AnthropicProvider behavior)

Two questions, both no-ops (single short prompt, ~tens of input tokens):

  Q1  Raw AsyncAnthropic transport
      AsyncAnthropic(auth_token=…, default_headers=…).messages.create(...)
      with the multi-block Claude Code system shape. Proves the SDK +
      OAuth combo accepts our headers.

  Q2  Pydantic-ai abstraction
      Wrap the same client in AnthropicProvider(anthropic_client=…),
      build an AnthropicModel + Agent, run a tiny prompt. Confirms
      pydantic-ai doesn't strip / reframe the headers and system prompt
      in a way the OAuth gate rejects.

GREEN on both = the runtime migration holds. Either fails = something
upstream changed and the runtime path needs investigation.

Run from repo root:

    venv/bin/python scripts/smoke_pydantic_oauth.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Ensure repo root is importable regardless of cwd.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _section(title: str) -> None:
    print()
    print("─" * 72)
    print(title)
    print("─" * 72)


async def q1_raw_async_anthropic() -> bool:
    """Q1 — raw AsyncAnthropic with auth_token + Claude Code gates."""
    _section("Q1: AsyncAnthropic + auth_token + multi-block system")

    try:
        from anthropic import AsyncAnthropic
    except ImportError:
        print("FAIL — anthropic SDK not installed")
        return False

    from pipeline._claude_oauth_auth import (
        CLAUDE_API_BASE_URL,
        CLAUDE_CODE_SESSION_ID,
        CLAUDE_CODE_USER_AGENT,
        CLAUDE_REQUIRED_BETAS,
        CLAUDE_STAINLESS_HEADERS,
        get_valid_access_token,
        is_available,
        system_blocks_with_prefix,
    )

    if not is_available():
        print("SKIP — Claude Code creds not found (set CLIPER_CLAUDE_CREDS or run `claude` to log in)")
        return False

    token = get_valid_access_token()
    default_headers = {
        "anthropic-beta": ",".join(CLAUDE_REQUIRED_BETAS),
        "anthropic-version": "2023-06-01",
        "User-Agent": CLAUDE_CODE_USER_AGENT,
        "X-Claude-Code-Session-Id": CLAUDE_CODE_SESSION_ID,
        **CLAUDE_STAINLESS_HEADERS,
    }
    client = AsyncAnthropic(
        auth_token=token,                    # → Authorization: Bearer <token>
        default_headers=default_headers,
        base_url=CLAUDE_API_BASE_URL,
    )

    system_blocks = system_blocks_with_prefix("Be concise and direct.")
    print(f"system blocks: {len(system_blocks)} (billing, prefix, instructions)")

    try:
        resp = await client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=64,
            system=system_blocks,
            messages=[{"role": "user", "content": "say hi in two words"}],
        )
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL — {type(exc).__name__}: {exc}")
        return False
    finally:
        await client.close()

    text_parts = [b.text for b in resp.content if getattr(b, "type", None) == "text"]
    print(f"PASS — model={resp.model} stop_reason={resp.stop_reason}")
    print(f"  reply: {' '.join(text_parts)[:160]!r}")
    print(f"  usage: in={resp.usage.input_tokens} out={resp.usage.output_tokens}")
    return True


async def q2_via_pydantic_ai() -> bool:
    """Q2 — same client wrapped in pydantic-ai Agent."""
    _section("Q2: pydantic-ai Agent with the OAuth-flavored AsyncAnthropic")

    try:
        from anthropic import AsyncAnthropic
        from pydantic_ai import Agent
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider
    except ImportError as exc:
        print(f"FAIL — import error: {exc}")
        return False

    from pipeline._claude_oauth_auth import (
        AGENT_SDK_SYSTEM_PREFIX,
        CLAUDE_API_BASE_URL,
        CLAUDE_CODE_BILLING_HEADER_VALUE,
        CLAUDE_CODE_SESSION_ID,
        CLAUDE_CODE_USER_AGENT,
        CLAUDE_REQUIRED_BETAS,
        CLAUDE_STAINLESS_HEADERS,
        get_valid_access_token,
        is_available,
    )

    if not is_available():
        print("SKIP — Claude Code creds not found")
        return False

    token = get_valid_access_token()
    default_headers = {
        "anthropic-beta": ",".join(CLAUDE_REQUIRED_BETAS),
        "anthropic-version": "2023-06-01",
        "User-Agent": CLAUDE_CODE_USER_AGENT,
        "X-Claude-Code-Session-Id": CLAUDE_CODE_SESSION_ID,
        **CLAUDE_STAINLESS_HEADERS,
    }
    client = AsyncAnthropic(
        auth_token=token,
        default_headers=default_headers,
        base_url=CLAUDE_API_BASE_URL,
    )

    # Pydantic-ai's `system_prompt=` is a string; we concatenate the OAuth
    # prefix + a billing-attribution line + our base instructions. If the
    # OAuth gate insists on the multi-block shape, this call will 4xx and
    # we'll learn the abstraction can't carry our shape — at which point
    # the migration plan needs an extra step (custom AnthropicModel
    # subclass or extra_body system override).
    concatenated_system = (
        f"x-anthropic-billing-header: {CLAUDE_CODE_BILLING_HEADER_VALUE}\n\n"
        f"{AGENT_SDK_SYSTEM_PREFIX}\n\n"
        "Be concise and direct."
    )

    provider = AnthropicProvider(anthropic_client=client)
    model = AnthropicModel("claude-haiku-4-5", provider=provider)
    agent = Agent(model, system_prompt=concatenated_system)

    try:
        result = await agent.run("say hi in two words")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL — {type(exc).__name__}: {exc}")
        await client.close()
        return False

    print("PASS — pydantic-ai Agent ran the OAuth-flavored client")
    print(f"  output: {str(result.output)[:160]!r}")
    try:
        usage = result.usage()
        print(f"  usage: in={getattr(usage, 'request_tokens', '?')} "
              f"out={getattr(usage, 'response_tokens', '?')}")
    except Exception:
        pass
    await client.close()
    return True


async def main() -> int:
    q1_ok = await q1_raw_async_anthropic()
    q2_ok = await q2_via_pydantic_ai()

    _section("Verdict")
    if q1_ok and q2_ok:
        print("GREEN — full migration to pydantic-ai for claude_oauth is mechanical.")
        return 0
    if q1_ok and not q2_ok:
        print("AMBER — SDK transport works; pydantic-ai abstraction rejects something.")
        print("        Migration needs a custom system-block override path.")
        return 1
    print("RED — base SDK + OAuth combo failed. Stay on httpx for now.")
    return 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
