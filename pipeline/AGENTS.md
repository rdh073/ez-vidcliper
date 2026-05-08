# Pipeline Guidelines

## Scope

This directory owns video download/validation, audio extraction, transcription,
highlight scoring, scene detection, face tracking, subtitle styling, and FFmpeg
rendering.

## Conventions

- Keep provider adapters isolated in `pipeline/transcribers/` and
  `pipeline/llm_providers/`.
- Preserve the transcript contract: transcribers return
  `{"segments": list[dict], "words": list[dict]}`.
- Do not silently drop word timestamps unless the provider cannot supply them;
  karaoke behavior depends on this distinction.
- Treat subprocess and network calls as failure boundaries. Raise clear
  provider-specific errors instead of leaking raw stack traces where possible.
- Keep FFmpeg command construction explicit and test helper logic separately.

## Validation

Use targeted tests for the changed pipeline surface:

```bash
venv/bin/python -m pytest tests/test_transcriber*.py tests/test_llm_provider_registry.py -q
venv/bin/python -m pytest tests/test_clipper.py tests/test_scene_detector.py -q
```

Run `venv/bin/python -m pytest -q` before finalizing cross-pipeline changes.
