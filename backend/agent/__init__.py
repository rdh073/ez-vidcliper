"""Agent runtime adapter — see backend/agent/runtime.py.

Default runtime is ``auto``: when any LLM provider is configured (API key in
env or Claude Code OAuth creds present), the live runtime takes over. The
live runtime uses pydantic-ai for generic providers (gemini / openai /
anthropic_api / etc.) and a direct Anthropic Messages API streamer for
``claude_oauth`` (Claude Code login). Without configured creds the
zero-dependency stub keeps the frontend usable.

Set ``CLIPER_AGENT_RUNTIME`` explicitly to ``live`` or ``stub`` to force
either path.
"""
from .runtime import (
    AgentEvent,
    AgentRuntime,
    LiveAgentRuntime,
    StubAgentRuntime,
    get_runtime,
    set_runtime,
)
from .tools import build_tool_specs

__all__ = [
    "AgentEvent",
    "AgentRuntime",
    "LiveAgentRuntime",
    "StubAgentRuntime",
    "build_tool_specs",
    "get_runtime",
    "set_runtime",
]
