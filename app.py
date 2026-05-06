import streamlit as st
import os
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="VidCliper AI",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Custom CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

/* Base */
html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background: #080810;
    color: #e2e2f0;
}

/* Hide default streamlit elements */
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding: 2rem 2.5rem 4rem; max-width: 1100px; }

/* Sidebar */
[data-testid="stSidebar"] {
    background: #0e0e1a;
    border-right: 1px solid #1e1e32;
}
[data-testid="stSidebar"] .block-container { padding: 2rem 1.5rem; }

/* Hero header */
.hero {
    padding: 3rem 0 2rem;
    text-align: center;
}
.hero-badge {
    display: inline-block;
    padding: 4px 14px;
    border-radius: 99px;
    background: rgba(124, 58, 237, 0.15);
    border: 1px solid rgba(124, 58, 237, 0.4);
    color: #a78bfa;
    font-size: 0.75rem;
    font-weight: 500;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    margin-bottom: 1.2rem;
}
.hero-title {
    font-size: 3rem;
    font-weight: 700;
    letter-spacing: -0.03em;
    background: linear-gradient(135deg, #ffffff 30%, #a78bfa 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    line-height: 1.1;
    margin-bottom: 0.75rem;
}
.hero-sub {
    color: #6b6b8a;
    font-size: 1rem;
    font-weight: 400;
}

/* Section label */
.section-label {
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #5a5a7a;
    margin-bottom: 0.75rem;
    margin-top: 1.75rem;
}

/* Input card */
.input-card {
    background: #0e0e1a;
    border: 1px solid #1e1e32;
    border-radius: 16px;
    padding: 1.5rem;
    margin-bottom: 1rem;
}

/* Stat cards */
.stats-row {
    display: flex;
    gap: 12px;
    margin: 1.5rem 0;
}
.stat-card {
    flex: 1;
    background: #0e0e1a;
    border: 1px solid #1e1e32;
    border-radius: 12px;
    padding: 1rem 1.2rem;
}
.stat-value {
    font-size: 1.6rem;
    font-weight: 700;
    color: #ffffff;
    line-height: 1;
}
.stat-label {
    font-size: 0.72rem;
    color: #5a5a7a;
    margin-top: 4px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
}

/* Result clip card */
.clip-card {
    background: #0e0e1a;
    border: 1px solid #1e1e32;
    border-radius: 16px;
    padding: 1.4rem 1.6rem;
    margin-bottom: 1rem;
    transition: border-color 0.2s;
}
.clip-card:hover { border-color: #3d3d5c; }
.clip-num {
    font-size: 0.65rem;
    font-weight: 600;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: #7c3aed;
    margin-bottom: 0.3rem;
}
.clip-title {
    font-size: 1.05rem;
    font-weight: 600;
    color: #e2e2f0;
    margin-bottom: 0.5rem;
}
.clip-meta {
    font-size: 0.8rem;
    color: #5a5a7a;
    display: flex;
    gap: 16px;
    margin-bottom: 0.6rem;
}
.clip-reason {
    font-size: 0.82rem;
    color: #8888aa;
    line-height: 1.5;
    border-left: 2px solid #2a2a42;
    padding-left: 10px;
    margin-top: 0.5rem;
}
.badge-format {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 99px;
    background: rgba(124, 58, 237, 0.12);
    border: 1px solid rgba(124, 58, 237, 0.3);
    color: #a78bfa;
    font-size: 0.68rem;
    font-weight: 500;
}

/* API status */
.api-row {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 0;
    border-bottom: 1px solid #1a1a28;
    font-size: 0.82rem;
    color: #8888aa;
}
.dot-ok { color: #34d399; font-size: 0.6rem; }
.dot-err { color: #f87171; font-size: 0.6rem; }

/* Log box */
.log-box {
    background: #07070f;
    border: 1px solid #1a1a2e;
    border-radius: 10px;
    padding: 1rem 1.2rem;
    font-family: 'JetBrains Mono', 'Fira Code', monospace;
    font-size: 0.78rem;
    color: #7c7c9e;
    line-height: 1.7;
    max-height: 260px;
    overflow-y: auto;
}

/* Override streamlit widgets */
[data-testid="stSlider"] { padding: 0.2rem 0; }

div[data-testid="stTabs"] [data-baseweb="tab-list"] {
    background: transparent;
    gap: 4px;
}
div[data-testid="stTabs"] [data-baseweb="tab"] {
    background: #0e0e1a;
    border-radius: 8px;
    color: #6b6b8a;
    font-size: 0.82rem;
    padding: 6px 16px;
    border: 1px solid #1e1e32;
}
div[data-testid="stTabs"] [aria-selected="true"] {
    background: rgba(124, 58, 237, 0.15) !important;
    color: #a78bfa !important;
    border-color: rgba(124, 58, 237, 0.4) !important;
}

/* Primary button */
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #7c3aed, #6d28d9);
    border: none;
    border-radius: 10px;
    color: white;
    font-weight: 600;
    font-size: 0.9rem;
    padding: 0.65rem 1.5rem;
    letter-spacing: 0.02em;
    transition: opacity 0.2s, transform 0.15s;
    width: 100%;
}
.stButton > button[kind="primary"]:hover {
    opacity: 0.9;
    transform: translateY(-1px);
}

/* Secondary button / download */
.stDownloadButton > button {
    background: #13131f;
    border: 1px solid #2a2a40;
    border-radius: 8px;
    color: #a0a0c0;
    font-size: 0.78rem;
    padding: 0.4rem 0.8rem;
    transition: border-color 0.2s, color 0.2s;
    width: 100%;
}
.stDownloadButton > button:hover {
    border-color: #7c3aed;
    color: #a78bfa;
}

/* Toggle */
[data-testid="stToggle"] { margin: 0.25rem 0; }

/* Number input */
[data-testid="stNumberInput"] input {
    background: #13131f;
    border: 1px solid #1e1e32;
    border-radius: 8px;
    color: #e2e2f0;
}

/* Text input */
[data-testid="stTextInput"] input {
    background: #13131f;
    border: 1px solid #1e1e32;
    border-radius: 10px;
    color: #e2e2f0;
    font-size: 0.9rem;
    padding: 0.6rem 1rem;
}
[data-testid="stTextInput"] input:focus {
    border-color: #7c3aed;
    box-shadow: 0 0 0 2px rgba(124, 58, 237, 0.15);
}

/* File uploader */
[data-testid="stFileUploader"] {
    background: #0e0e1a;
    border: 1px dashed #2a2a42;
    border-radius: 12px;
}

/* Progress bar */
[data-testid="stProgressBar"] > div > div {
    background: linear-gradient(90deg, #7c3aed, #a78bfa);
    border-radius: 99px;
}

/* Expander → disable, kita pakai HTML card */
div[data-testid="stExpander"] {
    background: #0e0e1a;
    border: 1px solid #1e1e32;
    border-radius: 14px;
}

/* Divider */
hr { border-color: #1a1a2e; }

/* Slider thumb */
[data-testid="stSlider"] [data-baseweb="slider"] [data-testid="stSliderThumb"] {
    background: #7c3aed;
}

/* Widget labels — paksa keliatan di dark theme */
[data-testid="stWidgetLabel"] p,
[data-testid="stWidgetLabel"] span,
.stSlider label, .stSlider p,
.stNumberInput label, .stNumberInput p,
.stToggle label p, .stToggle p,
label { color: #c0c0d8 !important; font-size: 0.8rem !important; }

/* Section label sidebar */
.section-label { color: #7070a0 !important; }

/* Number input text */
[data-testid="stNumberInput"] input { color: #e2e2f0 !important; }

/* Slider current value */
[data-testid="stThumbValue"] { color: #a78bfa !important; }
</style>
""", unsafe_allow_html=True)


# ── API check (no sidebar) ─────────────────────────────────────────────────────
groq_ok = bool(os.environ.get("GROQ_API_KEY"))
gemini_ok = bool(os.environ.get("GEMINI_API_KEY"))


# ── Hero ───────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="hero">
    <div class="hero-badge">SOP BUNTUT</div>
    <div class="hero-title">Turn long videos into<br>viral short clips</div>
    <div class="hero-sub">Upload video atau paste URL YouTube — AI detect highlight terbaik,<br>potong otomatis, siap upload ke Reels, Shorts, atau TikTok.</div>
</div>
""", unsafe_allow_html=True)


# ── Settings ───────────────────────────────────────────────────────────────────
st.markdown('<div class="section-label">Output Settings</div>', unsafe_allow_html=True)

sa, sb, sc = st.columns([1, 1, 1])
with sa:
    num_clips = st.number_input("Jumlah Clip", min_value=1, max_value=20, value=5, step=1)
with sb:
    min_dur = st.number_input("Min Durasi (dtk)", min_value=10, max_value=300, value=30, step=5)
with sc:
    max_dur = st.number_input("Max Durasi (dtk)", min_value=10, max_value=300, value=90, step=5)

ra, rb, rc = st.columns([1.2, 1, 1])
_REFRAME_LABELS = {
    "face":   "🎯 Face-tracked 9:16 (rekomendasi)",
    "blur":   "🌫 Blur background 9:16",
    "center": "✂️ Center crop 9:16",
    "none":   "🖥 Landscape 16:9",
}
with ra:
    reframe_label = st.selectbox(
        "Reframe Mode",
        list(_REFRAME_LABELS.values()),
        index=0,
    )
    reframe = next(k for k, v in _REFRAME_LABELS.items() if v == reframe_label)
with rb:
    karaoke = st.toggle("💬 Karaoke captions", value=True)
with rc:
    hook_overlay = st.toggle("🪝 Hook overlay", value=True)

st.markdown('<div style="height:0.5rem"></div>', unsafe_allow_html=True)


# ── Input ──────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-label">Video Source</div>', unsafe_allow_html=True)

tab_url, tab_file = st.tabs(["  🔗  YouTube URL  ", "  📁  Upload File  "])

source = None

with tab_url:
    st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
    yt_url = st.text_input(
        "url",
        placeholder="https://www.youtube.com/watch?v=...",
        label_visibility="collapsed",
    )
    if yt_url:
        source = yt_url
        st.markdown(f'<div style="font-size:0.78rem;color:#34d399;margin-top:4px;">✓ URL siap diproses</div>', unsafe_allow_html=True)

with tab_file:
    st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
    uploaded = st.file_uploader(
        "upload",
        type=["mp4", "mkv", "mov", "avi", "webm"],
        label_visibility="collapsed",
    )
    if uploaded:
        tmp_path = str(Path("temp") / uploaded.name)
        Path("temp").mkdir(exist_ok=True)
        with open(tmp_path, "wb") as f:
            f.write(uploaded.read())
        source = tmp_path
        st.markdown(f'<div style="font-size:0.78rem;color:#34d399;margin-top:4px;">✓ {uploaded.name} — siap diproses</div>', unsafe_allow_html=True)


# ── Validation & Run ───────────────────────────────────────────────────────────
st.markdown('<div style="height:1.5rem"></div>', unsafe_allow_html=True)

disabled = not source or not groq_ok or not gemini_ok or min_dur >= max_dur
run = st.button("Generate Clips →", type="primary", disabled=disabled)

if not source:
    st.markdown('<div style="font-size:0.8rem;color:#3d3d5c;text-align:center;margin-top:0.5rem;">Masukkan URL atau upload video untuk mulai</div>', unsafe_allow_html=True)
elif min_dur >= max_dur:
    st.markdown('<div style="font-size:0.8rem;color:#f87171;text-align:center;margin-top:0.5rem;">Min durasi harus lebih kecil dari max</div>', unsafe_allow_html=True)
elif not (groq_ok and gemini_ok):
    st.markdown('<div style="font-size:0.8rem;color:#f87171;text-align:center;margin-top:0.5rem;">API key belum lengkap — cek file .env</div>', unsafe_allow_html=True)


# ── Pipeline ───────────────────────────────────────────────────────────────────
if run:
    output_dir = "output"
    Path(output_dir).mkdir(exist_ok=True)
    for f in Path(output_dir).glob("*.mp4"): f.unlink()
    for f in Path(output_dir).glob("*.srt"): f.unlink()
    meta = Path(output_dir) / "clips_metadata.json"
    if meta.exists(): meta.unlink()
    if "results" in st.session_state:
        del st.session_state["results"]

    st.markdown('<div style="height:1.5rem"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-label">Processing</div>', unsafe_allow_html=True)

    progress = st.progress(0)
    status = st.empty()
    log_placeholder = st.empty()
    log_lines = []

    def log(msg, pct=None, icon="›"):
        log_lines.append(f"{icon}  {msg}")
        log_placeholder.markdown(
            '<div class="log-box">' + "<br>".join(log_lines[-18:]) + "</div>",
            unsafe_allow_html=True,
        )
        if pct is not None:
            progress.progress(pct)
        status.markdown(f'<div style="font-size:0.8rem;color:#5a5a7a;margin-top:6px;">{msg}</div>', unsafe_allow_html=True)

    try:
        from pipeline.downloader import download_video, use_local_file
        from pipeline.audio_extractor import extract_audio
        from pipeline.transcriber import transcribe
        from pipeline.highlight_detector import detect_highlights
        from pipeline.scene_detector import detect_scenes, snap_to_scene
        from pipeline.face_tracker import track_face_centers
        from pipeline.subtitle_styler import generate_karaoke_ass
        from pipeline.clipper import cut_clip, export_srt, sanitize_filename, probe_resolution

        log("Mengambil video...", 0.05, "📥")
        if source.startswith("http://") or source.startswith("https://"):
            video_path = download_video(source, "temp")
        else:
            video_path = use_local_file(source)
        in_w, in_h = probe_resolution(video_path)
        log(f"Video siap — {Path(video_path).name}  ({in_w}x{in_h})", 0.12, "✓")

        log("Mengekstrak audio...", 0.15, "🔊")
        audio_path = extract_audio(video_path, "temp")

        log("Mentranskrip word-level (Groq Whisper)...", 0.20, "🎙")
        tx = transcribe(audio_path)
        segments, words = tx["segments"], tx["words"]
        log(f"{len(segments)} segmen, {len(words)} kata", 0.40, "✓")

        log(f"Memilih {num_clips} highlight viral (Gemini)...", 0.42, "🤖")
        highlights = detect_highlights(segments, num_clips, min_dur, max_dur)
        log(f"{len(highlights)} highlight (sorted by virality)", 0.55, "✓")

        log("Menganalisis scene boundaries...", 0.57, "🎬")
        scenes = detect_scenes(video_path)
        log(f"{len(scenes)} scene", 0.60, "✓")

        is_vert = reframe in ("face", "blur", "center")
        target_w, target_h = (1080, 1920) if is_vert else (in_w, in_h)
        log(f"Memotong clips [{_REFRAME_LABELS[reframe]}]...", 0.62, "✂️")

        results = []
        for i, h in enumerate(highlights, 1):
            start, end = snap_to_scene(h["start"], h["end"], scenes)
            title = sanitize_filename(h["title"])
            clip_path = os.path.join(output_dir, f"clip_{i:02d}_{title}.mp4")

            face_centers = None
            if reframe == "face":
                face_centers = track_face_centers(video_path, start, end, sample_fps=2.0)

            karaoke_path = None
            if karaoke and words:
                karaoke_path = os.path.join("temp", f"_kara_{i:02d}_{title}.ass")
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
                temp_dir="temp",
            )

            clip_segs = [s for s in segments if s["end"] > start and s["start"] < end]
            srt_path = clip_path.replace(".mp4", ".srt")
            export_srt(clip_segs, srt_path, offset=start)

            results.append({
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
            })
            pct = 0.62 + (i / len(highlights)) * 0.36
            log(f"Clip {i}/{len(highlights)} score={h['virality_score']} — {round(end-start)}s",
                pct, "✓")

        with open(os.path.join(output_dir, "clips_metadata.json"), "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)

        progress.progress(1.0)
        status.empty()
        log_placeholder.empty()
        st.session_state["results"] = results

    except Exception as e:
        progress.empty()
        status.empty()
        st.markdown(f'<div style="color:#f87171;font-size:0.85rem;padding:1rem;background:#1a0a0a;border-radius:10px;border:1px solid #3d1515;">⚠ {e}</div>', unsafe_allow_html=True)
        st.stop()


# ── Results ────────────────────────────────────────────────────────────────────
results = st.session_state.get("results")

if results:
    total_dur = sum(r["duration"] for r in results)
    fmt = results[0].get("format", "16:9")

    st.markdown('<div style="height:1rem"></div>', unsafe_allow_html=True)

    # Stats row
    st.markdown(f"""
    <div class="stats-row">
        <div class="stat-card">
            <div class="stat-value">{len(results)}</div>
            <div class="stat-label">Clips Generated</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">{int(total_dur)}s</div>
            <div class="stat-label">Total Duration</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">{fmt}</div>
            <div class="stat-label">Format</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">AI</div>
            <div class="stat-label">Highlight Detection</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown('<div class="section-label">Generated Clips</div>', unsafe_allow_html=True)

    def fmt_time(s):
        m, sec = divmod(int(s), 60)
        return f"{m:02d}:{sec:02d}"

    def _score_color(s):
        if s >= 85: return "#34d399"
        if s >= 70: return "#a78bfa"
        if s >= 50: return "#fbbf24"
        return "#f87171"

    for clip in results:
        score = clip.get("virality_score", 0)
        score_col = _score_color(score)
        title_line = f"Clip {clip['index']}  ·  {clip['title']}  ·  ⚡ {score}"
        with st.expander(title_line, expanded=True):
            # Info + download row
            left, right = st.columns([3, 1])
            with left:
                hook_html = (
                    f"<div style=\"font-size:0.92rem;font-weight:600;color:#e2e2f0;"
                    f"margin-bottom:0.5rem;letter-spacing:0.01em;\">🪝 {clip['hook']}</div>"
                    if clip.get("hook") else ""
                )
                st.markdown(f"""
                {hook_html}
                <div class="clip-meta">
                    <span>⏱ {fmt_time(clip['start'])} → {fmt_time(clip['end'])}</span>
                    <span>⏳ {clip['duration']}s</span>
                    <span class="badge-format">{clip['format']}</span>
                    <span style="color:{score_col};font-weight:600;">⚡ {score}/100</span>
                </div>
                <div class="clip-reason">{clip['reason']}</div>
                """, unsafe_allow_html=True)

            with right:
                if os.path.exists(clip["clip_path"]):
                    with open(clip["clip_path"], "rb") as f:
                        st.download_button(
                            "⬇ MP4",
                            data=f,
                            file_name=Path(clip["clip_path"]).name,
                            mime="video/mp4",
                            key=f"mp4_{clip['index']}",
                            use_container_width=True,
                        )
                if os.path.exists(clip["srt_path"]):
                    with open(clip["srt_path"], "rb") as f:
                        st.download_button(
                            "⬇ SRT",
                            data=f,
                            file_name=Path(clip["srt_path"]).name,
                            mime="text/plain",
                            key=f"srt_{clip['index']}",
                            use_container_width=True,
                        )

            # Video preview
            if os.path.exists(clip["clip_path"]):
                st.markdown('<div style="margin-top:1rem;"></div>', unsafe_allow_html=True)
                # Kalau vertical, tampilkan lebih kecil agar tidak terlalu lebar
                if clip.get("format") == "9:16":
                    col_pad1, col_vid, col_pad2 = st.columns([2, 1, 2])
                    with col_vid:
                        st.video(clip["clip_path"])
                else:
                    st.video(clip["clip_path"])
