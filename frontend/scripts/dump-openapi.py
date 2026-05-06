#!/usr/bin/env python3
"""Dump the FastAPI OpenAPI schema to stdout for openapi-typescript codegen.

Usage (from repo root):
    python frontend/scripts/dump-openapi.py > frontend/openapi.json

Imports the backend app offline so we don't need uvicorn running. The frontend
codegen pipes the result into ``openapi-typescript`` to produce
``frontend/src/lib/api-schema.ts``.
"""
import json
import sys
from pathlib import Path

# Make the repo root importable so `backend.app` resolves regardless of cwd.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app import app  # noqa: E402

json.dump(app.openapi(), sys.stdout, ensure_ascii=False, indent=2)
