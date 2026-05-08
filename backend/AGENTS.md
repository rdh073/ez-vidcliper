# Backend Guidelines

## Scope

This directory owns the FastAPI app, route handlers, settings surface, SQLite
job store, background workers, and dashboard assistant runtime.

## Conventions

- Keep API contracts in `backend/schemas.py`; do not return ad hoc response
  shapes when a schema already exists.
- Keep route modules thin. Put reusable readiness, provider, and capability
  logic in small backend helpers such as `provider_status.py` or
  `job_capabilities.py`.
- Preserve hot-reload settings behavior: settings patches must update
  `os.environ`, persist to `.env.local`, and bust dependent caches.
- Treat `backend/agent/runtime.py` as a provider boundary. Verify Pydantic-AI,
  Anthropic, OpenAI-compatible, and deferred-tool changes with focused tests.

## Validation

Run focused backend tests first, then the broader suite when behavior changes:

```bash
venv/bin/python -m pytest tests/test_backend_api.py tests/test_agent_route.py -q
venv/bin/python -m pytest -q
```

## Security

Never expose secret values in responses. Redact API keys, keep `.env.local`
local, and restrict file-listing or path tools to VidCliper-controlled paths.
