# Repository Guidelines

## Project Structure & Module Organization

VidCliper AI has a Python backend and video pipeline with a React dashboard.
Core clipping/transcription/rendering code lives in `pipeline/`. FastAPI routes,
agent runtime code, settings, and job persistence live in `backend/`. Frontend
source is in `frontend/src/`, with reusable UI in `frontend/src/components/`,
state in `frontend/src/store/`, and API helpers/types in `frontend/src/lib/`.
Tests live in `tests/` and mirror backend, pipeline, provider, and frontend API
behavior. Long-lived docs are in `docs/`. Runtime artifacts such as `temp/`,
`output/`, `data/vidcliper.db`, `frontend/dist/`, and `frontend/node_modules/`
should not be treated as source.

## Build, Test, and Development Commands

- `bash scripts/dev.sh` sets up dependencies and starts backend `:8000` plus
  frontend `:5173`.
- `source venv/bin/activate && pip install -r requirements-dev.txt` prepares
  the Python test environment.
- `venv/bin/python -m pytest -q` runs the full Python test suite.
- `cd frontend && npm run dev` starts Vite only.
- `cd frontend && npm run build` type-checks and builds the dashboard.
- `cd frontend && npm run lint` runs TypeScript checking with `tsc --noEmit`.
- `cd frontend && npm run gen:types` regenerates `src/lib/api-schema.ts` from
  the backend OpenAPI schema.

## Coding Style & Naming Conventions

Use 4-space indentation for Python and keep functions small, explicit, and
typed where existing code is typed. Follow current module naming:
`snake_case.py` for Python modules, `test_*.py` for tests, and PascalCase React
components in `.tsx` files. Prefer existing provider/registry patterns over new
abstractions. Keep comments brief and only where behavior is non-obvious.

## Testing Guidelines

Use `pytest`; `pytest.ini` enables `asyncio_mode = auto`. Add or update tests
next to the behavior changed, especially for provider routing, settings,
agent events, API contracts, and rendering helpers. For targeted work, run the
smallest relevant test first, then the full suite before finalizing.

## Commit & Pull Request Guidelines

Recent commits use short imperative subjects, for example
`Fix chat runtime for compatible LLM providers`. Keep subjects specific and
under one line. PRs should include a concise behavior summary, test commands
run, linked issue if any, and screenshots for dashboard/UI changes.

## Security & Configuration Tips

Never commit secrets or local credentials. Keep runtime overrides in
`.env.local` and document new env vars in README/settings code. Be careful with
OAuth, API-key, and file-listing changes: preserve local-only boundaries and
avoid broad filesystem access outside VidCliper-controlled paths.
