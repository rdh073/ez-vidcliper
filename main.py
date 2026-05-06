import os
import json
from pathlib import Path
from dotenv import load_dotenv

from pipeline.downloader import download_video, use_local_file
from pipeline.audio_extractor import extract_audio
from pipeline.transcriber import transcribe, segments_to_text
from pipeline.highlight_detector import detect_highlights
from pipeline.scene_detector import detect_scenes, snap_to_scene
from pipeline.clipper import cut_clip, export_srt, burn_subtitles, sanitize_filename

load_dotenv()


def run_pipeline(
    source: str,
    num_clips: int = 5,
    min_dur: int = 30,
    max_dur: int = 180,
    vertical: bool = False,
    burn_subs: bool = False,
    output_dir: str = "output",
    temp_dir: str = "temp",
) -> list[dict]:
    """
    Pipeline utama VidCliper AI.

    Args:
        source: YouTube URL atau path file video lokal
        num_clips: jumlah clip yang mau digenerate
        min_dur: durasi minimum clip (detik)
        max_dur: durasi maksimum clip (detik)
        vertical: output 9:16 dengan blur background (untuk Reels/Shorts/TikTok)
        burn_subs: bakar subtitle ke dalam video atau tidak
        output_dir: folder output clip
        temp_dir: folder temporary

    Returns:
        List of clip info dicts
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    Path(temp_dir).mkdir(parents=True, exist_ok=True)

    # Step 1: Ambil video
    print("\n[1/6] Mengambil video...")
    if source.startswith("http://") or source.startswith("https://"):
        video_path = download_video(source, temp_dir)
    else:
        video_path = use_local_file(source)
    print(f"      Video: {video_path}")

    # Step 2: Extract audio
    print("\n[2/6] Mengekstrak audio...")
    audio_path = extract_audio(video_path, temp_dir)
    print(f"      Audio: {audio_path}")

    # Step 3: Transcribe
    print("\n[3/6] Mentranskrip audio (Groq Whisper)...")
    segments = transcribe(audio_path)
    print(f"      {len(segments)} segmen ditemukan")

    # Step 4: Detect highlights
    print(f"\n[4/6] Mendeteksi {num_clips} highlight terbaik (Gemini)...")
    highlights = detect_highlights(segments, num_clips, min_dur, max_dur)
    print(f"      {len(highlights)} highlight ditemukan")

    # Step 5: Detect scenes & snap cut points
    print("\n[5/6] Mendeteksi scene boundaries...")
    scenes = detect_scenes(video_path)
    print(f"      {len(scenes)} scene ditemukan")

    # Step 6: Cut clips
    fmt_label = "9:16 vertikal (Reels)" if vertical else "16:9 landscape"
    print(f"\n[6/6] Memotong clips [{fmt_label}]...")
    results = []
    for i, h in enumerate(highlights, 1):
        start, end = snap_to_scene(h["start"], h["end"], scenes)
        title = sanitize_filename(h["title"])
        clip_filename = f"clip_{i:02d}_{title}.mp4"
        clip_path = os.path.join(output_dir, clip_filename)

        # Cut clip
        cut_clip(video_path, start, end, clip_path, vertical=vertical)

        # Export SRT
        clip_segments = [
            s for s in segments
            if s["end"] > start and s["start"] < end
        ]
        srt_path = clip_path.replace(".mp4", ".srt")
        export_srt(clip_segments, srt_path, offset=start)

        # Burn subtitles kalau diminta
        if burn_subs and clip_segments:
            burned_path = clip_path.replace(".mp4", "_subbed.mp4")
            burn_subtitles(clip_path, srt_path, burned_path)

        clip_info = {
            "index": i,
            "title": h["title"],
            "reason": h["reason"],
            "start": start,
            "end": end,
            "duration": round(end - start, 2),
            "format": "9:16" if vertical else "16:9",
            "clip_path": clip_path,
            "srt_path": srt_path,
        }
        results.append(clip_info)
        print(f"      [{i}/{len(highlights)}] {clip_filename} ({clip_info['duration']}s)")

    # Simpan metadata
    meta_path = os.path.join(output_dir, "clips_metadata.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\nSelesai! {len(results)} clip tersimpan di folder '{output_dir}/'")
    print(f"Metadata: {meta_path}")
    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="VidCliper AI - Auto clip generator")
    parser.add_argument("source", help="YouTube URL atau path file video")
    parser.add_argument("--clips", type=int, default=5, help="Jumlah clip (default: 5)")
    parser.add_argument("--min-dur", type=int, default=30, help="Durasi minimum detik (default: 30)")
    parser.add_argument("--max-dur", type=int, default=180, help="Durasi maksimum detik (default: 180)")
    parser.add_argument("--vertical", action="store_true", help="Output 9:16 blur background untuk Reels/Shorts/TikTok")
    parser.add_argument("--burn-subs", action="store_true", help="Burn subtitle ke video")
    parser.add_argument("--output", default="output", help="Folder output (default: output)")

    args = parser.parse_args()

    run_pipeline(
        source=args.source,
        num_clips=args.clips,
        min_dur=args.min_dur,
        max_dur=args.max_dur,
        vertical=args.vertical,
        burn_subs=args.burn_subs,
        output_dir=args.output,
    )
