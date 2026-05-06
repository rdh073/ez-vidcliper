"""Agent runtime adapter — see docs/agent-runtime.md.

Default runtime is ``auto``: configured API-key providers or Claude Code OAuth
credentials select the LangGraph production agent, otherwise the
zero-dependency stub keeps the frontend usable without live LLM config. Set
``CLIPER_AGENT_RUNTIME`` explicitly to ``langgraph`` or ``stub`` to force
either path.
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
