# Test Guidelines

## Scope

This directory contains pytest coverage for backend routes, agent runtime,
settings, provider registries, transcribers, job storage, and pipeline helpers.

## Conventions

- Name tests `test_*.py` and keep new tests close to the behavior they prove.
- Prefer deterministic fakes/mocks over live network calls.
- Preserve env isolation with `monkeypatch`; clear provider keys when tests
  depend on auto-selection.
- For agent/provider bugs, assert the exact provider, model, base URL, emitted
  event, or error shape that regressed.
- Avoid broad fixture changes unless multiple tests genuinely share the same
  setup contract.

## Commands

```bash
venv/bin/python -m pytest tests/<file>.py -q
venv/bin/python -m pytest -q
```

Run targeted tests first while iterating, then the full suite before finishing
shared backend, pipeline, or settings changes.
