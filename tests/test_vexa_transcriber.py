"""Tests for the Vexa transcriber HTTP adapter."""
from __future__ import annotations

import httpx

from pipeline.transcribers import vexa


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200, text: str = "") -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = text
        self.request = httpx.Request("POST", "http://vexa.test/v1/audio/transcriptions")

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("bad", request=self.request, response=self)

    def json(self) -> dict:
        return self._payload


def test_vexa_transcribe_posts_openai_style_multipart(tmp_path, monkeypatch):
    audio = tmp_path / "speech.wav"
    audio.write_bytes(b"fake-audio")

    monkeypatch.setenv("CLIPER_VEXA_BASE_URL", "http://vexa.test")
    monkeypatch.setenv("CLIPER_VEXA_MODEL", "large-v3-turbo")
    monkeypatch.setenv("CLIPER_VEXA_LANGUAGE", "id")
    monkeypatch.setenv("CLIPER_VEXA_TIMESTAMP_GRANULARITIES", "word")
    monkeypatch.setenv("CLIPER_VEXA_TIMEOUT", "12")

    captured: dict = {}

    def fake_post(url, *, data, files, timeout):
        filename, file_obj, content_type = files["file"]
        captured.update(
            {
                "url": url,
                "data": data,
                "filename": filename,
                "file_bytes": file_obj.read(),
                "content_type": content_type,
                "timeout": timeout,
            }
        )
        return _FakeResponse(
            {
                "text": "halo dunia",
                "language": "id",
                "duration": 1.4,
                "segments": [
                    {
                        "start": 0,
                        "end": 1.4,
                        "text": " halo dunia ",
                        "words": [
                            {"start": 0.0, "end": 0.6, "word": "halo"},
                            {"start": 0.7, "end": 1.4, "word": "dunia"},
                        ],
                    }
                ],
            }
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    out = vexa.transcribe(str(audio))

    assert captured["url"] == "http://vexa.test/v1/audio/transcriptions"
    assert captured["data"] == {
        "model": "large-v3-turbo",
        "response_format": "verbose_json",
        "timestamp_granularities": "word",
        "task": "transcribe",
        "temperature": "0",
        "language": "id",
    }
    assert captured["filename"] == "speech.wav"
    assert captured["file_bytes"] == b"fake-audio"
    assert captured["content_type"] == "audio/wav"
    assert captured["timeout"] == 12.0
    assert out == {
        "segments": [{"start": 0.0, "end": 1.4, "text": "halo dunia"}],
        "words": [
            {"start": 0.0, "end": 0.6, "word": "halo"},
            {"start": 0.7, "end": 1.4, "word": "dunia"},
        ],
    }


def test_vexa_language_auto_omits_language(tmp_path, monkeypatch):
    audio = tmp_path / "speech.mp3"
    audio.write_bytes(b"x")
    monkeypatch.setenv("CLIPER_VEXA_BASE_URL", "http://vexa.test")
    monkeypatch.setenv("CLIPER_VEXA_LANGUAGE", "auto")

    captured: dict = {}

    def fake_post(url, *, data, files, timeout):
        captured["data"] = data
        return _FakeResponse({"text": "plain text only", "duration": 2.0})

    monkeypatch.setattr(httpx, "post", fake_post)

    out = vexa.transcribe(str(audio))

    assert "language" not in captured["data"]
    assert out == {
        "segments": [{"start": 0.0, "end": 2.0, "text": "plain text only"}],
        "words": [],
    }
