import os
import subprocess
from pathlib import Path
import yt_dlp


def _is_valid_video(filepath: str) -> bool:
    """Cek file video valid pake ffprobe."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=codec_type", "-of", "csv=p=0", filepath],
        capture_output=True, text=True,
    )
    return result.returncode == 0 and "video" in result.stdout


def download_video(url: str, output_dir: str = "temp") -> str:
    """Download video dari YouTube URL pake yt-dlp, dengan validasi dan re-download kalau corrupt."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    output_template = os.path.join(output_dir, "%(id)s.%(ext)s")

    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "merge_output_format": "mp4",
        "outtmpl": output_template,
        "quiet": False,
        "no_warnings": False,
        "retries": 10,
        "fragment_retries": 10,
        "retry_sleep_functions": {"http": lambda n: 2 ** n},
        "continuedl": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filepath = ydl.prepare_filename(info)
        if not filepath.endswith(".mp4"):
            filepath = os.path.splitext(filepath)[0] + ".mp4"

    # Validasi file hasil download
    if not os.path.exists(filepath) or not _is_valid_video(filepath):
        # File corrupt atau incomplete — hapus dan re-download tanpa resume
        if os.path.exists(filepath):
            os.remove(filepath)
        # Cari dan hapus file .part yang mungkin masih ada
        for part in Path(output_dir).glob(f"{Path(filepath).stem}*"):
            part.unlink(missing_ok=True)

        ydl_opts["continuedl"] = False  # force fresh download
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filepath = ydl.prepare_filename(info)
            if not filepath.endswith(".mp4"):
                filepath = os.path.splitext(filepath)[0] + ".mp4"

        if not _is_valid_video(filepath):
            raise RuntimeError(f"File video masih corrupt setelah re-download: {filepath}")

    return filepath


def use_local_file(filepath: str) -> str:
    """Validasi file lokal yang diupload."""
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"File tidak ditemukan: {filepath}")
    if not filepath.lower().endswith((".mp4", ".mkv", ".mov", ".avi", ".webm")):
        raise ValueError("Format tidak didukung. Gunakan mp4, mkv, mov, avi, atau webm.")
    if not _is_valid_video(filepath):
        raise RuntimeError(f"File video corrupt atau tidak bisa dibaca: {filepath}")
    return filepath
