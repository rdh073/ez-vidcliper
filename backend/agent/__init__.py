"""Agent runtime adapter — see docs/agent-runtime.md.

Default runtime is StubAgentRuntime (zero deps, scripted SSE event sequence)
so the frontend can be developed without API keys. Set environment variable
``CLIPER_AGENT_RUNTIME=langgraph`` to enable the production agent graph.
"""
from .runtime import (
    AgentEvent,
    AgentRuntime,
    LangGraphAgentRuntime,
    StubAgentRuntime,
    get_runtime,
    set_runtime,
)
from .tools import build_tool_specs

__all__ = [
    "AgentEvent",
    "AgentRuntime",
    "LangGraphAgentRuntime",
    "StubAgentRuntime",
    "build_tool_specs",
    "get_runtime",
    "set_runtime",
]
