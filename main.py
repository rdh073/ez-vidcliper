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
from pipeline.clip_renderer import RenderOptions, render_clip
from pipeline.clipper import probe_resolution

load_dotenv()

# (stage, percent, message) — percent is integer 0-100
ProgressCallback = Callable[[str, int, str], None]


def run_pipeline(
    source: str,
    num_clips: int = 5,
    min_dur: int = 30,
    max_dur: int = 180,
    reframe: str = "face",
    aspect_ratio: str = "9:16",
    karaoke: bool = True,
    hook_overlay: bool = True,
    tracker: str = "auto",
    template: Optional[dict] = None,
    output_dir: str = "output",
    temp_dir: str = "temp",
    user_prompt: Optional[str] = None,
    transcriber: Optional[str] = None,
    llm_provider: Optional[str] = None,
    llm_model: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> list[dict]:
    """OpusClip-style pipeline. Returns just the clip metadata list."""
    return run_pipeline_with_context(
        source=source,
        num_clips=num_clips, min_dur=min_dur, max_dur=max_dur,
        reframe=reframe, aspect_ratio=aspect_ratio,
        karaoke=karaoke, hook_overlay=hook_overlay,
        tracker=tracker, template=template,
        output_dir=output_dir, temp_dir=temp_dir,
        user_prompt=user_prompt,
        transcriber=transcriber,
        llm_provider=llm_provider,
        llm_model=llm_model,
        on_progress=on_progress,
    )["clips"]


def run_pipeline_with_context(
    source: str,
    num_clips: int = 5,
    min_dur: int = 30,
    max_dur: int = 180,
    reframe: str = "face",
    aspect_ratio: str = "9:16",
    karaoke: bool = True,
    hook_overlay: bool = True,
    tracker: str = "auto",
    template: Optional[dict] = None,
    output_dir: str = "output",
    temp_dir: str = "temp",
    user_prompt: Optional[str] = None,
    transcriber: Optional[str] = None,
    llm_provider: Optional[str] = None,
    llm_model: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> dict:
    """Same as run_pipeline but also returns video_path, transcript, scenes, in_w, in_h.

    The extra context lets a caller (e.g. backend rerender endpoint) re-cut a single
    clip without paying for download/transcribe/scene-detect again.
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
    from pipeline.transcribers import supports_word_timestamps as _supports_words
    import os as _os
    tx_name = transcriber or _os.environ.get("CLIPER_TRANSCRIBER", "groq")
    emit("transcribe", 20, f"Transcribing with {tx_name}")
    tx = transcribe(audio_path, provider=tx_name)
    segments, words = tx["segments"], tx["words"]
    if karaoke and not _supports_words(tx_name):
        emit("transcribe", 38, f"{tx_name} has no word timestamps — disabling karaoke")
        karaoke = False
    emit("transcribe", 40, f"{len(segments)} segments, {len(words)} words")

    # 4. Detect highlights with virality score + hook
    llm_name = llm_provider or _os.environ.get("CLIPER_LLM_PROVIDER", "gemini")
    emit("highlights", 42, f"Scoring {num_clips} highlights via {llm_name}")
    highlights = detect_highlights(
        segments, num_clips, min_dur, max_dur,
        user_prompt=user_prompt,
        provider=llm_name,
        model=llm_model,
        source=source,
        audio_path=audio_path,
    )
    emit("highlights", 55, f"{len(highlights)} highlights selected")

    # 5. Scene boundaries
    emit("scenes", 57, "Detecting scene boundaries")
    scenes = detect_scenes(video_path)
    emit("scenes", 60, f"{len(scenes)} scenes detected")

    # 6. Cut clips
    fmt_label = {
        "face": "face-tracked",
        "blur": "blur-bg",
        "center": "center-crop",
        "split": "split (top context + bottom face)",
        "multi": "multi-speaker (stacked)",
        "none": "source",
    }.get(reframe, reframe)
    emit("render", 62, f"Rendering clips [{aspect_ratio} {fmt_label}]")

    render_opts = RenderOptions(
        reframe=reframe,
        aspect_ratio=aspect_ratio,
        karaoke=karaoke,
        hook_overlay=hook_overlay,
        tracker=tracker,
        template=template,
        output_dir=output_dir,
        temp_dir=temp_dir,
    )

    results = []
    for i, h in enumerate(highlights, 1):
        start, end = snap_to_scene(h["start"], h["end"], scenes)
        clip_info = render_clip(
            video_path=video_path,
            start=start, end=end,
            highlight=h,
            index=i,
            in_w=in_w, in_h=in_h,
            segments=segments, words=words,
            options=render_opts,
        )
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

    # 7b. FCPXML editor handoff (Phase 7) — best-effort; "" on failure.
    from pipeline._fcpxml import export_fcpxml
    source_dur = max((float(r.get("end", 0) or 0) for r in results), default=0.0)
    fcpxml_path = export_fcpxml(
        source_video_path=video_path,
        source_duration=source_dur,
        clips=results,
        output_path=os.path.join(output_dir, "clips_timeline.fcpxml"),
    )
    if fcpxml_path:
        emit("metadata", 99, "Wrote clips_timeline.fcpxml for editors")

    emit("done", 100, f"Completed {len(results)} clips at {output_dir}")
    return {
        "clips": results,
        "video_path": video_path,
        "transcript": {"segments": segments, "words": words},
        "scenes": scenes,
        "in_w": in_w,
        "in_h": in_h,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="VidCliper AI - OpusClip-style auto clipper")
    parser.add_argument("source", help="YouTube URL atau path file video")
    parser.add_argument("--clips", type=int, default=5, help="Jumlah clip (default: 5)")
    parser.add_argument("--min-dur", type=int, default=30, help="Min durasi detik")
    parser.add_argument("--max-dur", type=int, default=180, help="Max durasi detik")
    parser.add_argument(
        "--reframe", default="face",
        choices=["face", "blur", "center", "split", "multi", "none"],
        help="Reframe mode (default: face). "
             "'split' = top context + bottom face (podcast/screencast), "
             "'multi' = two speakers stacked, "
             "'none' = source pass-through.",
    )
    parser.add_argument(
        "--aspect-ratio", default="9:16",
        choices=["9:16", "1:1", "16:9"],
        help="Output aspect ratio (default: 9:16). Honored when --reframe is "
             "face/blur/center; ignored for --reframe=none.",
    )
    parser.add_argument(
        "--tracker", default="auto",
        choices=["auto", "mediapipe", "haar", "scrfd"],
        help="Face tracker backend (default: auto). 'scrfd' = InsightFace, Apache-2.0.",
    )
    parser.add_argument(
        "--transcriber", default=None,
        choices=[
            None, "groq", "faster_whisper", "vexa",
            "openai_whisper", "openai_gpt4o", "openai_gpt4o_mini",
        ],
        help="Transcription provider. Default = $CLIPER_TRANSCRIBER or 'groq'. "
             "'faster_whisper' is FREE local; 'vexa' uses CLIPER_VEXA_BASE_URL.",
    )
    parser.add_argument(
        "--llm-provider", default=None,
        choices=[
            None, "claude_oauth", "anthropic_api", "gemini", "openai",
            "openrouter", "ollama", "deepseek", "qwen", "kimi", "xai",
            "minimax",
        ],
        help="LLM provider for highlight selection. Default = $CLIPER_LLM_PROVIDER or auto. "
             "'claude_oauth' is FREE for Claude Pro/Max subscribers (uses ~/.claude). "
             "'ollama' is FREE local; needs Ollama running + CLIPER_LLM_MODEL set. "
             "Other providers each take their own *_API_KEY env var.",
    )
    parser.add_argument(
        "--llm-model", default=None,
        help="Model override (e.g. 'gpt-4o-mini', 'anthropic/claude-haiku-4.5', "
             "'llama3.1:8b'). Default = $CLIPER_LLM_MODEL or provider default.",
    )
    parser.add_argument(
        "--prompt", default=None,
        help="Optional natural-language guidance for highlight selection.",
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
        aspect_ratio=args.aspect_ratio,
        karaoke=not args.no_karaoke,
        hook_overlay=not args.no_hook,
        tracker=args.tracker,
        user_prompt=args.prompt,
        transcriber=args.transcriber,
        llm_provider=args.llm_provider,
        llm_model=args.llm_model,
        output_dir=args.output,
    )
