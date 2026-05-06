# Agent Runtime — recommendation

The sidebar agent panel (see `docs/design-system/vidcliper-dashboard-design.md`)
needs a Python-side runtime to drive conversations, tool calls, and streaming.
Comparing the four serious 2026 options against our existing stack:

| Framework | Fit for our codebase | Verdict |
|---|---|---|
| **Pydantic AI** | Python + FastAPI native; Pydantic schemas already everywhere; provider-agnostic (matches our gemini/openai/openrouter/ollama abstraction); `@agent.tool` decorator turns existing route handlers into tools; native streaming via `agent.run_stream()`; `TestModel`/`FunctionModel` for unit tests | **Pick this** |
| LangGraph | Best for stateful graph orchestration with checkpoints / human-in-the-loop. We have a single-turn-with-tools use case — overkill, plus heavy LangChain dep tree | Defer until we need approval workflows |
| OpenAI Agents SDK | OpenAI-first design; vendor-locked despite LiteLLM shim. We already support 4 providers | Skip |
| CrewAI | Multi-agent role-based; we have one agent | Skip |

## Why Pydantic AI specifically wins for us

1. **Type-safe contract** — every tool's input/output is a Pydantic model. Our
   existing `JobStore`, `Clip`, `BrandTemplate` schemas drop straight in.
2. **Multi-provider out of the box** — Pydantic AI supports OpenAI, Anthropic,
   Google, Groq, Ollama natively. Maps 1:1 to our `pipeline/llm_providers/`
   registry — we can reuse the user's `CLIPER_LLM_PROVIDER` selection.
3. **FastAPI integration is the documented happy path** — `agent.run_stream()`
   inside an `async def chat` handler returning `StreamingResponse` with
   `media_type="text/event-stream"` is the official pattern.
4. **Lightweight dep** — `pip install pydantic-ai` adds ~5 packages. LangGraph
   pulls in the entire LangChain ecosystem.
5. **MIT license**.

## Architecture sketch

```
┌─────────────────────────────────────────────────────────────┐
│ Frontend (React)                                            │
│  AgentPanel ─→ POST /agent/sessions/{id}/messages           │
│             ←─ EventSource /agent/sessions/{id}/stream      │
└──────────────────────────┬──────────────────────────────────┘
                           │ SSE (token / tool_call / done)
┌──────────────────────────▼──────────────────────────────────┐
│ Backend (FastAPI)                                           │
│  routes/agent.py                                            │
│   ├─ POST /agent/sessions               create + persist    │
│   ├─ POST /agent/sessions/{id}/messages  enqueue user turn  │
│   └─ GET  /agent/sessions/{id}/stream    SSE token stream   │
│                                                             │
│  agent/runtime.py     ──────────  Pydantic AI Agent         │
│  agent/tools.py       ──────────  @agent.tool wrappers      │
│   ├─ list_jobs                                              │
│   ├─ get_job(job_id)                                        │
│   ├─ get_clip(clip_id)                                      │
│   ├─ patch_clip(clip_id, edits)                             │
│   └─ rerender_clip(clip_id)                                 │
│                                                             │
│  job_store.py         ──────────  agent_sessions/messages   │
└─────────────────────────────────────────────────────────────┘
```

## Tool surface (initial)

The agent's tools are direct wrappers around our existing JobStore methods. No
new business logic — the agent is the natural-language ingress for the
existing API.

| Tool | Wraps | Purpose |
|---|---|---|
| `list_jobs(limit=20)` | `store.list_jobs` | "show me my recent runs" |
| `get_job(job_id)` | `store.get_job` + `get_clips` | "explain why job X failed" |
| `get_clip(clip_id)` | `store.get_clip` | "why was clip 2 scored low?" |
| `patch_clip(clip_id, **edits)` | `store.update_clip` | "rename clip 1 to ..." / "extend clip 2 by 3 seconds" |
| `set_clip_reaction(clip_id, liked)` | `store.set_clip_reaction` | "like clip 3" / "dislike clip 5" |
| `rerender_clip(clip_id)` | `workers.rerender_clip` | "re-render clip 2 with blur" |

Future tools (deferred): `list_templates`, `create_template`, full `create_job`
ingestion.

## Persistence

Add two tables to `JobStore`:

```sql
CREATE TABLE agent_sessions (
    id TEXT PRIMARY KEY,
    job_id TEXT,                      -- optional context binding
    title TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL,
    provider TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE SET NULL
);

CREATE TABLE agent_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,               -- "user" | "assistant" | "tool"
    content TEXT NOT NULL,            -- JSON-encoded ModelMessage
    tokens_in INTEGER,
    tokens_out INTEGER,
    cost_usd REAL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES agent_sessions(id) ON DELETE CASCADE
);
```

`content` stores Pydantic AI's serialized `ModelMessage` (its `new_messages_json()`)
so we can reconstruct conversation history across requests without re-deriving
roles ourselves.

## DIP boundary

Add `pipeline.contracts.AgentRuntime` Protocol with the call shape:

```python
class AgentRuntime(Protocol):
    async def stream(
        self,
        user_message: str,
        history: list[dict],
        deps: Any,
    ) -> AsyncIterator[AgentEvent]: ...
```

`AgentEvent` is a discriminated union: `TokenEvent | ToolCallEvent |
ToolResultEvent | ErrorEvent | DoneEvent`. The frontend's SSE consumer parses
this same shape.

Default impl wraps Pydantic AI; tests inject a fake that yields scripted
events. Same DIP pattern we used for `PipelineRunner` and the LLM/transcriber
registries.
