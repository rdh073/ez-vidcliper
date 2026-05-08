# Backend image — FastAPI + uvicorn + ffmpeg.
#
# Built for local dev: source is bind-mounted from the host so uvicorn
# --reload picks up edits without rebuilding. Heavy CV deps (opencv,
# scenedetect, pydantic-ai, anthropic) live in the image so a code edit
# never re-resolves them.
FROM python:3.12-slim

# ffmpeg + ffprobe are required by pipeline.audio_extractor + clip_renderer.
# The CV stack uses opencv-python-headless so we don't need libgl1.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        curl \
        ca-certificates \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Source code is bind-mounted by docker-compose so we don't COPY it here —
# rebuilds would invalidate the wheel cache for every edit.

EXPOSE 8001

CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8001", "--reload", "--log-level", "info"]
