import os
import json
from pathlib import Path
from typing import Callable, Optional
from dotenv import load_dotenv

from pipeline.downloader import download_video, use_local_file
from pipeline.audio_extractor import extract_audio
from pipeline.transcriber import transcribe
from pipeline.highlight_detector import detect_highlights
from pipeline.scene_detector import detect_scenes, snap_to_scene
from pipeline.face_tracker import track_face_centers
from pipeline.subtitle_styler import generate_karaoke_ass
from pipeline.clipper import (
    cut_clip,
    export_srt,
    sanitize_filename,
    probe_resolution,
)

load_dotenv()

# (stage, percent, message) — percent is integer 0-100
ProgressCallback = Callable[[str, int, str], None]


def run_pipeline(
    source: str,
    num_clips: int = 5,
    min_dur: int = 30,
    max_dur: int = 180,
    reframe: str = "face",          # "face" | "blur" | "center" | "none"
    karaoke: bool = True,
    hook_overlay: bool = True,
    output_dir: str = "output",
    temp_dir: str = "temp",
    on_progress: Optional[ProgressCallback] = None,
) -> list[dict]:
    """
    Pipeline OpusClip-style.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    Path(temp_dir).mkdir(parents=True, exist_ok=True)

    def emit(stage: str, percent: int, message: str) -> None:
        print(f"[{percent:3d}%] {stage}: {message}")
        if on_progress is not None:
            try:
                on_progress(stage, percent, message)
            except Exception:
                # Never let a progress sink break the pipeline
                pass

    # 1. Ambil video
    emit("source", 5, "Fetching video")
    if source.startswith(("http://", "https://")):
        video_path = download_video(source, temp_dir)
    else:
        video_path = use_local_file(source)
    in_w, in_h = probe_resolution(video_path)
    emit("source", 12, f"Video ready ({in_w}x{in_h})")

    # 2. Extract audio
    emit("audio", 15, "Extracting audio")
    audio_path = extract_audio(video_path, temp_dir)

    # 3. Transcribe (segment + word level)
    emit("transcribe", 20, "Transcribing with Groq Whisper")
    tx = transcribe(audio_path)
    segments, words = tx["segments"], tx["words"]
    emit("transcribe", 40, f"{len(segments)} segments, {len(words)} words")

    # 4. Detect highlights with virality score + hook
    emit("highlights", 42, f"Scoring {num_clips} highlights via Gemini")
    highlights = detect_highlights(segments, num_clips, min_dur, max_dur)
    emit("highlights", 55, f"{len(highlights)} highlights selected")

    # 5. Scene boundaries
    emit("scenes", 57, "Detecting scene boundaries")
    scenes = detect_scenes(video_path)
    emit("scenes", 60, f"{len(scenes)} scenes detected")

    # 6. Cut clips
    fmt_label = {
        "face": "9:16 face-tracked",
        "blur": "9:16 blur-bg",
        "center": "9:16 center-crop",
        "none": "16:9 landscape",
    }.get(reframe, reframe)
    emit("render", 62, f"Rendering clips [{fmt_label}]")

    is_vert = reframe in ("face", "blur", "center")
    target_w, target_h = (1080, 1920) if is_vert else (in_w, in_h)

    results = []
    for i, h in enumerate(highlights, 1):
        start, end = snap_to_scene(h["start"], h["end"], scenes)
        title = sanitize_filename(h["title"])
        clip_filename = f"clip_{i:02d}_{title}.mp4"
        clip_path = os.path.join(output_dir, clip_filename)

        # Face track only if reframe=face
        face_centers = None
        if reframe == "face":
            face_centers = track_face_centers(video_path, start, end, sample_fps=2.0)

        # Karaoke ASS
        karaoke_path = None
        if karaoke and words:
            karaoke_path = os.path.join(
                temp_dir, f"_kara_{i:02d}_{title}.ass"
            )
            generate_karaoke_ass(
                words, karaoke_path,
                clip_start=start, clip_end=end,
                width=target_w, height=target_h,
            )

        hook_text = h.get("hook") if hook_overlay else None

        cut_clip(
            video_path, start, end, clip_path,
            reframe=reframe,
            karaoke_ass_path=karaoke_path,
            hook_text=hook_text,
            face_centers=face_centers,
            in_w=in_w, in_h=in_h,
            temp_dir=temp_dir,
        )

        # Plain SRT for download
        clip_segments = [s for s in segments if s["end"] > start and s["start"] < end]
        srt_path = clip_path.replace(".mp4", ".srt")
        export_srt(clip_segments, srt_path, offset=start)

        clip_info = {
            "index": i,
            "title": h["title"],
            "hook": h.get("hook", ""),
            "reason": h["reason"],
            "virality_score": h["virality_score"],
            "start": start,
            "end": end,
            "duration": round(end - start, 2),
            "format": "9:16" if is_vert else "16:9",
            "reframe": reframe,
            "clip_path": clip_path,
            "srt_path": srt_path,
        }
        results.append(clip_info)
        clip_pct = 62 + int((i / len(highlights)) * 36)
        emit(
            "render",
            min(clip_pct, 98),
            f"Clip {i}/{len(highlights)} score={h['virality_score']} ({clip_info['duration']}s)",
        )

    # 7. Metadata
    emit("metadata", 99, "Writing clips_metadata.json")
    meta_path = os.path.join(output_dir, "clips_metadata.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    emit("done", 100, f"Completed {len(results)} clips at {output_dir}")
    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="VidCliper AI - OpusClip-style auto clipper")
    parser.add_argument("source", help="YouTube URL atau path file video")
    parser.add_argument("--clips", type=int, default=5, help="Jumlah clip (default: 5)")
    parser.add_argument("--min-dur", type=int, default=30, help="Min durasi detik")
    parser.add_argument("--max-dur", type=int, default=180, help="Max durasi detik")
    parser.add_argument(
        "--reframe", default="face",
        choices=["face", "blur", "center", "none"],
        help="Mode reframe (default: face). 'none' = horizontal 16:9.",
    )
    parser.add_argument("--no-karaoke", action="store_true", help="Disable burned karaoke captions")
    parser.add_argument("--no-hook", action="store_true", help="Disable hook text overlay")
    parser.add_argument("--output", default="output", help="Folder output")

    args = parser.parse_args()

    run_pipeline(
        source=args.source,
        num_clips=args.clips,
        min_dur=args.min_dur,
        max_dur=args.max_dur,
        reframe=args.reframe,
        karaoke=not args.no_karaoke,
        hook_overlay=not args.no_hook,
        output_dir=args.output,
    )
