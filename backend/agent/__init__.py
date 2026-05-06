"""Agent runtime adapter — see docs/agent-runtime.md.

Default runtime is StubAgentRuntime (zero deps, scripted SSE event sequence)
so the frontend can be developed without API keys. Set environment variable
``CLIPER_AGENT_RUNTIME=pydantic_ai`` to enable the production adapter (which
requires ``pip install pydantic-ai``).
"""
from .runtime import (
    AgentEvent,
    AgentRuntime,
    StubAgentRuntime,
    get_runtime,
    set_runtime,
)
from .tools import build_tool_specs

__all__ = [
    "AgentEvent",
    "AgentRuntime",
    "StubAgentRuntime",
    "build_tool_specs",
    "get_runtime",
    "set_runtime",
]
