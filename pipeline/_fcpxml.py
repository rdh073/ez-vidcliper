"""FCPXML export for editor handoff (Phase 7).

Emits an FCPXML 1.10 document representing the rendered clips as one event
with markers, plus per-clip media references. Plays in DaVinci Resolve,
Final Cut Pro, and (with minor handling) Adobe Premiere Pro.

We don't model the entire FCPXML schema — just enough for the receiving
editor to import the source video, jump to each highlight by marker, and
optionally drop the rendered MP4s onto a v2 lane.

No external dep: pure ``xml.etree`` for tree construction + serialization.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


def _seconds_to_rational(secs: float, frame_rate: int = 30) -> str:
    """FCPXML rational time format: '<frames * 1>/<rate>s'.

    Quantizes ``secs`` to the nearest frame so timecodes line up cleanly
    when imported. 30fps default matches the renderer's intro/outro pass.
    """
    frames = max(0, int(round(float(secs) * frame_rate)))
    return f"{frames}/{frame_rate}s"


def export_fcpxml(
    *,
    source_video_path: str,
    source_duration: float,
    clips: list[dict[str, Any]],
    output_path: str,
    frame_rate: int = 30,
) -> str:
    """Write an FCPXML timeline pointing at ``source_video_path`` with one
    marker per clip. Returns ``output_path`` on success, ``""`` on failure.

    The receiving editor sees:
      - A single ``project`` named "VidCliper Highlights"
      - One sequence using the source's full duration
      - One ``asset-clip`` covering [0..duration] with a marker at each
        highlight's start time, labeled by the highlight title.
    """
    try:
        Path(os.path.dirname(output_path)).mkdir(parents=True, exist_ok=True)

        fcpxml = ET.Element("fcpxml", attrib={"version": "1.10"})
        resources = ET.SubElement(fcpxml, "resources")

        # Standard 1080p 30fps format. (The source may not actually be 1080p,
        # but FCPXML format declarations are advisory; receiving editors
        # rebuild from the asset itself.)
        ET.SubElement(resources, "format", attrib={
            "id": "r1",
            "name": "FFVideoFormat1080p30",
            "frameDuration": f"1/{frame_rate}s",
            "width": "1920",
            "height": "1080",
        })
        # The single source-video asset.
        asset_uri = Path(source_video_path).resolve().as_uri()
        ET.SubElement(resources, "asset", attrib={
            "id": "r2",
            "name": Path(source_video_path).stem,
            "src": asset_uri,
            "duration": _seconds_to_rational(source_duration, frame_rate),
            "hasVideo": "1",
            "hasAudio": "1",
            "format": "r1",
        })

        library = ET.SubElement(fcpxml, "library")
        event = ET.SubElement(library, "event", attrib={"name": "VidCliper Highlights"})
        project = ET.SubElement(event, "project", attrib={"name": "Highlights Timeline"})
        sequence = ET.SubElement(project, "sequence", attrib={
            "format": "r1",
            "duration": _seconds_to_rational(source_duration, frame_rate),
            "tcStart": "0/1s",
            "tcFormat": "NDF",
        })
        spine = ET.SubElement(sequence, "spine")
        asset_clip = ET.SubElement(spine, "asset-clip", attrib={
            "name": Path(source_video_path).stem,
            "ref": "r2",
            "offset": "0/1s",
            "start": "0/1s",
            "duration": _seconds_to_rational(source_duration, frame_rate),
        })

        for c in clips:
            start = float(c.get("start", 0) or 0)
            end = float(c.get("end", start) or start)
            duration = max(1.0 / frame_rate, end - start)
            title = str(c.get("title", "") or "Highlight")
            ET.SubElement(asset_clip, "marker", attrib={
                "start": _seconds_to_rational(start, frame_rate),
                "duration": _seconds_to_rational(duration, frame_rate),
                "value": title,
            })

        tree = ET.ElementTree(fcpxml)
        ET.indent(tree, space="  ")
        tree.write(output_path, encoding="utf-8", xml_declaration=True)
        return output_path
    except Exception:
        return ""
