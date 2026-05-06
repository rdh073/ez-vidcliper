# Agent Runtime

The dashboard assistant uses a small backend port:

```python
AgentRuntime.stream(...) -> AsyncIterator[AgentEvent]
```

`backend/routes/agent.py` owns SSE, persistence, and the per-turn tool execution
gate. `backend/agent/tools.py` owns the declarative tool registry. The production
runtime is `LangGraphAgentRuntime`, which owns the model/tool loop.

## Runtime Selection

Set `CLIPER_AGENT_RUNTIME`:

| Value | Behavior |
| --- | --- |
| `stub` | Local scripted stream, no LLM credentials. |
| `langgraph` | Production graph using the selected LLM provider. Claude OAuth uses native Anthropic tool calls; other registered providers use a JSON tool-command protocol. |
| `auto` | Uses `langgraph` when an API-key provider or Claude Code credentials exist, otherwise `stub`. |

There is no Pydantic AI runtime path. LangGraph is the only production agent
orchestrator.

## Boundary

The route passes two separate concepts into the runtime:

- `tools`: executable tools for this user turn. Empty means the model cannot
  call tools.
- `deps["tool_registry"]`: non-executable registry metadata so the model can
  answer inventory questions accurately.

This keeps casual chat such as `hi` cheap and tool-free while still allowing
questions like "how many tools do you have?" to use the real registry.

## LangGraph Loop

`LangGraphAgentRuntime` builds a graph with these nodes:

| Node | Responsibility |
| --- | --- |
| `call_model` | Calls the selected LLM provider and emits tokens/tool calls. |
| `run_tools` | Executes local tool functions and emits tool results. |
| `tool_loop_error` | Emits a bounded-loop error if tool use does not terminate. |

The graph repeats `call_model -> run_tools -> call_model` until the model stops
requesting tools or `MAX_TOOL_LOOPS` is reached.

## Prompt Shape

Static assistant policy lives in `_BASE_AGENT_INSTRUCTIONS`. Per-turn tool
metadata lives in `ToolRuntimeContext.system_block()`. For Claude OAuth these
are separate system blocks in the Anthropic request, after the Claude Code
billing attribution and Agent SDK prefix from `pipeline/_claude_oauth_auth.py`.
For other providers they are composed into the provider prompt.

## Provider Scope

The LangGraph runtime supports the providers registered in
`pipeline.llm_providers`. `provider="claude_oauth"` / `"claude_code"` keeps the
native Anthropic Messages API path. Providers such as `deepseek`, `gemini`,
`openai`, `openrouter`, `qwen`, `kimi`, `xai`, `minimax`, and `ollama` use the
same provider registry as highlight scoring.
