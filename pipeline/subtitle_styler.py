"""Karaoke / word-pop ASS subtitle generator (OpusClip / Submagic style)."""
import os
from pathlib import Path
from typing import Optional


# Colors in ASS are &HAABBGGRR (alpha + BGR)
YELLOW = "&H0000FFFF"   # vibrant yellow active word
WHITE = "&H00FFFFFF"
BLACK_OUTLINE = "&H00000000"
SHADOW = "&H64000000"   # 40% black drop shadow


# Default style — used when no brand template is supplied
DEFAULT_STYLE = {
    "caption_font_name": "Arial Black",
    "caption_font_size_pct_vert": 0.050,   # 96/1920
    "caption_font_size_pct_horiz": 0.059,  # 64/1080
    "caption_primary_color": YELLOW,
    "caption_secondary_color": WHITE,
    "caption_outline_color": BLACK_OUTLINE,
    "caption_outline_width": 6,
    "caption_shadow_color": SHADOW,
    "caption_margin_v_pct_vert": 0.22,
    "caption_margin_v_pct_horiz": 0.12,
}


def _ass_time(t: float) -> str:
    """ASS uses H:MM:SS.cc (centiseconds, 2 digits)."""
    if t < 0:
        t = 0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{int(s):02d}.{int((s - int(s)) * 100):02d}"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _style_block(
    width: int,
    height: int,
    template: Optional[dict] = None,
) -> tuple[str, int, int]:
    """Return (style block, font size, marginV) tuned to output resolution.

    If ``template`` is provided, override font, sizes, colors, and margin.
    """
    style = {**DEFAULT_STYLE, **(template or {})}
    is_vert = height >= width

    if is_vert:
        size_pct = float(style.get(
            "caption_font_size_pct",
            style["caption_font_size_pct_vert"],
        ))
        margin_pct = float(style.get(
            "caption_margin_v_pct",
            style["caption_margin_v_pct_vert"],
        ))
    else:
        size_pct = float(style.get(
            "caption_font_size_pct",
            style["caption_font_size_pct_horiz"],
        ))
        margin_pct = float(style.get(
            "caption_margin_v_pct",
            style["caption_margin_v_pct_horiz"],
        ))

    font_size = max(16, int(round(height * size_pct)))
    margin_v = max(0, int(round(height * margin_pct)))

    font_name = str(style["caption_font_name"])
    primary = str(style["caption_primary_color"])
    secondary = str(style["caption_secondary_color"])
    outline_color = str(style["caption_outline_color"])
    outline_w = int(style["caption_outline_width"])
    shadow_color = str(style["caption_shadow_color"])

    block = (
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Pop,{font_name},{font_size},{primary},{secondary},"
        f"{outline_color},{shadow_color},1,0,0,0,100,100,0,0,1,{outline_w},3,2,60,60,{margin_v},1\n"
    )
    return block, font_size, margin_v


def _coerce_words(words: list[dict]) -> list[dict]:
    """Normalize and lightly merge ultra-short words to avoid strobe."""
    out = []
    for w in words:
        text = (w.get("word") or w.get("text") or "").strip()
        if not text:
            continue
        out.append({"start": float(w["start"]), "end": float(w["end"]), "word": text})

    # Merge any word with on-screen duration < 0.12s into the next one
    merged = []
    i = 0
    while i < len(out):
        cur = out[i]
        while (
            i + 1 < len(out)
            and (cur["end"] - cur["start"]) < 0.12
            and (out[i + 1]["start"] - cur["start"]) < 0.45
        ):
            cur = {
                "start": cur["start"],
                "end": out[i + 1]["end"],
                "word": cur["word"] + " " + out[i + 1]["word"],
            }
            i += 1
        merged.append(cur)
        i += 1
    return merged


def generate_karaoke_ass(
    words: list[dict],
    output_path: str,
    clip_start: float,
    clip_end: float,
    width: int,
    height: int,
    template: Optional[dict] = None,
) -> str:
    """
    Render word-pop karaoke ASS for the time window [clip_start, clip_end].
    Word timestamps are in absolute video seconds; rebased to clip-local time.

    Pass ``template`` (a dict matching brand_templates row fields) to override
    font, colors, sizes, and vertical position.
    """
    Path(os.path.dirname(output_path) or ".").mkdir(parents=True, exist_ok=True)

    style_block, _, _ = _style_block(width, height, template=template)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "ScaledBorderAndShadow: yes\n"
        "WrapStyle: 2\n\n"
    )

    events_header = (
        "\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text\n"
    )

    in_window = [
        w for w in _coerce_words(words)
        if w["end"] > clip_start and w["start"] < clip_end
    ]

    lines = []
    for w in in_window:
        s = max(0.0, w["start"] - clip_start)
        e = max(s + 0.05, min(clip_end - clip_start, w["end"] - clip_start))
        text = _escape(w["word"].upper())
        lines.append(
            f"Dialogue: 0,{_ass_time(s)},{_ass_time(e)},Pop,,0,0,0,,{text}"
        )

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(header + style_block + events_header + "\n".join(lines) + "\n")

    return output_path
