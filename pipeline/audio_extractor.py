import subprocess
import os
from pathlib import Path


def extract_audio(video_path: str, output_dir: str = "temp") -> str:
    """Extract audio dari video jadi .mp3 pake ffmpeg."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    base = Path(video_path).stem
    audio_path = os.path.join(output_dir, f"{base}_audio.mp3")

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",
        "-ar", "16000",
        "-ac", "1",
        "-b:a", "64k",
        audio_path,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg audio extraction error: {result.stderr}")

    return audio_path
