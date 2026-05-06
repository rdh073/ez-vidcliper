"""Gemini provider — current default. Cheap free tier."""
from __future__ import annotations

import os

from google import genai


DEFAULT_MODEL = "models/gemini-2.5-flash-lite"


def call(prompt: str, model: str | None = None) -> str:
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model=model or os.environ.get("CLIPER_LLM_MODEL", DEFAULT_MODEL),
        contents=prompt,
    )
    return (response.text or "").strip()
