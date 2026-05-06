"""Lightweight face tracker — OpenCV haar cascade + EMA smoothing.

Used to drive smart 9:16 crop. No GPU, no extra deps beyond opencv-python-headless.
"""
import cv2
import os
from typing import Optional


_CASCADE: Optional[cv2.CascadeClassifier] = None


def _cascade() -> cv2.CascadeClassifier:
    global _CASCADE
    if _CASCADE is None:
        path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        _CASCADE = cv2.CascadeClassifier(path)
    return _CASCADE


def track_face_centers(
    video_path: str,
    start: float,
    end: float,
    sample_fps: float = 2.0,
) -> list[tuple[float, float]]:
    """
    Sample faces between start..end (absolute seconds).
    Returns [(t_clip_seconds, x_center_normalized_0_1), ...] smoothed by EMA.
    Empty list if no faces detected anywhere in the window.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920.0
    step = max(1, int(round(src_fps / sample_fps)))

    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)
    cascade = _cascade()

    raw: list[tuple[float, float]] = []
    last_x_norm = 0.5
    frame_idx = 0
    end_ms = end * 1000.0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        ts_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
        if ts_ms > end_ms:
            break
        if frame_idx % step != 0:
            frame_idx += 1
            continue
        frame_idx += 1

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(
            gray, scaleFactor=1.2, minNeighbors=5, minSize=(60, 60)
        )
        if len(faces) > 0:
            # pick largest face
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
            cx_norm = (x + w / 2.0) / src_w
            last_x_norm = cx_norm
            raw.append(((ts_ms / 1000.0) - start, max(0.0, min(1.0, cx_norm))))
        else:
            raw.append(((ts_ms / 1000.0) - start, last_x_norm))

    cap.release()

    if not raw or not any(_face_actually_seen(raw)):
        return []

    return _smooth_ema(raw, alpha=0.35)


def _face_actually_seen(samples: list[tuple[float, float]]) -> list[bool]:
    """Return list flagging samples where center is non-default (heuristic)."""
    # If everything is exactly 0.5 we never saw a face
    return [abs(x - 0.5) > 0.001 for _, x in samples]


def _smooth_ema(
    samples: list[tuple[float, float]], alpha: float = 0.35
) -> list[tuple[float, float]]:
    """Exponential moving average to remove jitter."""
    if not samples:
        return []
    smoothed = [samples[0]]
    s = samples[0][1]
    for t, x in samples[1:]:
        s = alpha * x + (1 - alpha) * s
        smoothed.append((t, s))
    return smoothed
