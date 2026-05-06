"""Face tracker with multiple backends.

- ``haar``: OpenCV cascade — lightweight, bundled, decent for talking heads.
- ``mediapipe``: BlazeFace via ``mediapipe`` — better recall, especially profile.

The pipeline calls :func:`track_face_centers` which dispatches on a backend hint.
``auto`` (the default) picks ``mediapipe`` if importable, else ``haar``.
"""
from __future__ import annotations

import os
from typing import Optional

import cv2


_HAAR_CASCADE: Optional[cv2.CascadeClassifier] = None


def _haar() -> cv2.CascadeClassifier:
    global _HAAR_CASCADE
    if _HAAR_CASCADE is None:
        path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        _HAAR_CASCADE = cv2.CascadeClassifier(path)
    return _HAAR_CASCADE


def _mediapipe_available() -> bool:
    try:
        import mediapipe  # noqa: F401
    except ImportError:
        return False
    return True


def _scrfd_available() -> bool:
    try:
        import insightface  # noqa: F401
    except ImportError:
        return False
    return True


def _resolve_backend(hint: str) -> str:
    if hint == "auto":
        # Priority: best free/license-clean option first
        if _scrfd_available():
            return "scrfd"
        if _mediapipe_available():
            return "mediapipe"
        return "haar"
    if hint == "mediapipe":
        if not _mediapipe_available():
            raise RuntimeError(
                "tracker='mediapipe' requested but mediapipe is not installed; "
                "install with `pip install mediapipe`"
            )
        return "mediapipe"
    if hint in ("scrfd", "insightface"):
        if not _scrfd_available():
            raise RuntimeError(
                "tracker='scrfd' requested but insightface is not installed; "
                "install with `pip install insightface onnxruntime`"
            )
        return "scrfd"
    if hint == "haar":
        return "haar"
    raise ValueError(f"Unknown tracker backend: {hint!r}")


# ── Public dispatcher ──────────────────────────────────────────────────────────

def track_face_centers(
    video_path: str,
    start: float,
    end: float,
    sample_fps: float = 2.0,
    tracker: str = "auto",
    deadzone: float = 0.03,
) -> list[tuple[float, float]]:
    """Sample face centers between start..end (absolute seconds).

    Returns ``[(t_clip_seconds, x_center_normalized_0_1), ...]`` smoothed by EMA
    and filtered by ``deadzone`` to suppress sub-jitter pans. Empty if no faces
    were ever detected.
    """
    backend = _resolve_backend(tracker)
    if backend == "mediapipe":
        raw = _sample_mediapipe(video_path, start, end, sample_fps)
    elif backend == "scrfd":
        raw = _sample_scrfd(video_path, start, end, sample_fps)
    else:
        raw = _sample_haar(video_path, start, end, sample_fps)

    if not raw or not any(_face_actually_seen(raw)):
        return []

    smoothed = _smooth_ema(raw, alpha=0.35)
    return _apply_deadzone(smoothed, deadzone=deadzone)


# ── Haar backend ───────────────────────────────────────────────────────────────

def _sample_haar(
    video_path: str, start: float, end: float, sample_fps: float
) -> list[tuple[float, float]]:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920.0
    step = max(1, int(round(src_fps / sample_fps)))

    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)
    cascade = _haar()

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
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
            cx_norm = (x + w / 2.0) / src_w
            last_x_norm = cx_norm
            raw.append(((ts_ms / 1000.0) - start, max(0.0, min(1.0, cx_norm))))
        else:
            raw.append(((ts_ms / 1000.0) - start, last_x_norm))

    cap.release()
    return raw


# ── MediaPipe backend ──────────────────────────────────────────────────────────

def _sample_mediapipe(
    video_path: str, start: float, end: float, sample_fps: float
) -> list[tuple[float, float]]:
    """BlazeFace via mediapipe.solutions.face_detection.

    Better recall than Haar, especially for profile / partial faces.
    """
    import mediapipe as mp  # local import keeps dep optional

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920.0
    step = max(1, int(round(src_fps / sample_fps)))

    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)

    raw: list[tuple[float, float]] = []
    last_x_norm = 0.5
    frame_idx = 0
    end_ms = end * 1000.0

    detector = mp.solutions.face_detection.FaceDetection(
        model_selection=1, min_detection_confidence=0.5
    )
    try:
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

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = detector.process(rgb)
            if result.detections:
                # Pick highest-confidence detection
                det = max(result.detections, key=lambda d: d.score[0] if d.score else 0)
                box = det.location_data.relative_bounding_box
                cx_norm = box.xmin + box.width / 2.0
                last_x_norm = cx_norm
                raw.append(((ts_ms / 1000.0) - start, max(0.0, min(1.0, cx_norm))))
            else:
                raw.append(((ts_ms / 1000.0) - start, last_x_norm))
    finally:
        detector.close()
        cap.release()

    return raw


# ── InsightFace SCRFD backend ──────────────────────────────────────────────────

_SCRFD_APP = None


def _scrfd_app():
    """Lazy-load InsightFace's FaceAnalysis app with SCRFD detector.

    Apache-2.0 licensed, ~17 MB model, 95.16% Easy / 83.05% Hard mAP at 4.9ms.
    Configurable via ``CLIPER_SCRFD_MODEL`` (default "buffalo_sc" — small bundle).
    """
    global _SCRFD_APP
    if _SCRFD_APP is None:
        from insightface.app import FaceAnalysis
        bundle = os.environ.get("CLIPER_SCRFD_MODEL", "buffalo_sc")
        _SCRFD_APP = FaceAnalysis(
            name=bundle,
            allowed_modules=["detection"],  # skip recognition/landmark — faster
        )
        # ctx_id=-1 → CPU; >=0 → GPU index. det_size 640 is the SCRFD standard.
        _SCRFD_APP.prepare(ctx_id=-1, det_size=(640, 640))
    return _SCRFD_APP


def _sample_scrfd(
    video_path: str, start: float, end: float, sample_fps: float
) -> list[tuple[float, float]]:
    """Sample face centers via InsightFace SCRFD."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920.0
    step = max(1, int(round(src_fps / sample_fps)))

    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)
    app = _scrfd_app()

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

        faces = app.get(frame)
        if faces:
            # InsightFace returns bbox in pixel coords [x1, y1, x2, y2]
            face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
            x1, _, x2, _ = face.bbox
            cx_norm = (x1 + (x2 - x1) / 2.0) / src_w
            last_x_norm = cx_norm
            raw.append(((ts_ms / 1000.0) - start, max(0.0, min(1.0, cx_norm))))
        else:
            raw.append(((ts_ms / 1000.0) - start, last_x_norm))

    cap.release()
    return raw


# ── Multi-speaker support (Phase 6) ───────────────────────────────────────────

def find_speaker_centers(
    video_path: str,
    start: float,
    end: float,
    sample_fps: float = 1.0,
    tracker: str = "auto",
    max_speakers: int = 2,
) -> list[float]:
    """Return up to ``max_speakers`` static x-center positions, sorted left→right.

    Used by the multi-speaker layout: instead of per-frame tracking (which
    would shake), we cluster every face we ever see during the clip into N
    groups by horizontal position and return the median of each cluster.

    Returns ``[]`` if no faces were ever detected. Returns 1 center if only
    one speaker was seen — caller can decide to fall back to single-face
    layout.
    """
    backend = _resolve_backend(tracker)
    if backend == "mediapipe":
        all_centers = _sample_all_centers_mediapipe(video_path, start, end, sample_fps)
    elif backend == "scrfd":
        all_centers = _sample_all_centers_scrfd(video_path, start, end, sample_fps)
    else:
        all_centers = _sample_all_centers_haar(video_path, start, end, sample_fps)

    if not all_centers:
        return []

    return _cluster_speakers(all_centers, k=max_speakers)


def _cluster_speakers(centers: list[float], k: int) -> list[float]:
    """1-D k-medoids-ish clustering on x-centers. Tiny and deterministic.

    Runs a few k-means iterations on x positions only, then returns each
    cluster's median as the canonical speaker x-center, sorted left→right.
    """
    if not centers:
        return []
    sorted_xs = sorted(centers)
    k = max(1, min(k, len(set(round(x, 2) for x in sorted_xs))))
    if k == 1:
        return [_median(sorted_xs)]

    # Seed centroids by quantile (deterministic + reasonable for 1-D)
    seeds = [sorted_xs[int(i * (len(sorted_xs) - 1) / (k - 1))] for i in range(k)]
    seeds = sorted(set(seeds))
    if len(seeds) < k:
        # Degenerate (all values nearly equal) — collapse to single speaker.
        return [_median(sorted_xs)]

    for _ in range(8):  # ≤8 iters; converges fast on 1-D
        clusters: list[list[float]] = [[] for _ in seeds]
        for x in sorted_xs:
            i = min(range(len(seeds)), key=lambda j: abs(x - seeds[j]))
            clusters[i].append(x)
        new_seeds = [_median(c) if c else seeds[i] for i, c in enumerate(clusters)]
        if all(abs(a - b) < 1e-4 for a, b in zip(seeds, new_seeds)):
            break
        seeds = new_seeds

    seeds = sorted(seeds)
    # If all centers fit inside a single 10% window of the frame, the
    # detector is seeing the same speaker twice — collapse to one center.
    # (A real two-speaker shot has the faces at least ~15-20% apart.)
    if len(seeds) >= 2 and (max(seeds) - min(seeds)) < 0.10:
        return [_median(sorted_xs)]
    return seeds


def _median(xs: list[float]) -> float:
    n = len(xs)
    s = sorted(xs)
    if n % 2:
        return s[n // 2]
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _sample_all_centers_haar(
    video_path: str, start: float, end: float, sample_fps: float
) -> list[float]:
    """Yield x-center (normalized 0..1) of EVERY face Haar sees, not just the largest."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920.0
    step = max(1, int(round(src_fps / sample_fps)))
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)
    cascade = _haar()
    end_ms = end * 1000.0
    centers: list[float] = []
    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if cap.get(cv2.CAP_PROP_POS_MSEC) > end_ms:
            break
        if frame_idx % step != 0:
            frame_idx += 1
            continue
        frame_idx += 1
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(60, 60))
        for (x, _, w, _) in faces:
            cx = (x + w / 2.0) / src_w
            centers.append(max(0.0, min(1.0, cx)))
    cap.release()
    return centers


def _sample_all_centers_mediapipe(
    video_path: str, start: float, end: float, sample_fps: float
) -> list[float]:
    import mediapipe as mp

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, int(round(src_fps / sample_fps)))
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)
    end_ms = end * 1000.0
    centers: list[float] = []
    frame_idx = 0
    detector = mp.solutions.face_detection.FaceDetection(
        model_selection=1, min_detection_confidence=0.5
    )
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if cap.get(cv2.CAP_PROP_POS_MSEC) > end_ms:
                break
            if frame_idx % step != 0:
                frame_idx += 1
                continue
            frame_idx += 1
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = detector.process(rgb)
            if not result.detections:
                continue
            for det in result.detections:
                box = det.location_data.relative_bounding_box
                cx = box.xmin + box.width / 2.0
                centers.append(max(0.0, min(1.0, cx)))
    finally:
        detector.close()
        cap.release()
    return centers


def _sample_all_centers_scrfd(
    video_path: str, start: float, end: float, sample_fps: float
) -> list[float]:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920.0
    step = max(1, int(round(src_fps / sample_fps)))
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)
    app = _scrfd_app()
    end_ms = end * 1000.0
    centers: list[float] = []
    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if cap.get(cv2.CAP_PROP_POS_MSEC) > end_ms:
            break
        if frame_idx % step != 0:
            frame_idx += 1
            continue
        frame_idx += 1
        faces = app.get(frame)
        for f in faces or []:
            x1, _, x2, _ = f.bbox
            cx = (x1 + (x2 - x1) / 2.0) / src_w
            centers.append(max(0.0, min(1.0, cx)))
    cap.release()
    return centers


# ── Smoothing helpers (pure logic, fully testable) ────────────────────────────

def _face_actually_seen(samples: list[tuple[float, float]]) -> list[bool]:
    """Flag samples where center is non-default."""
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


def _apply_deadzone(
    samples: list[tuple[float, float]], deadzone: float = 0.03
) -> list[tuple[float, float]]:
    """Hold the current emitted center until the input drifts more than deadzone.

    Reduces tiny back-and-forth pans that look like the camera is wobbling.
    """
    if not samples or deadzone <= 0:
        return samples
    out = [samples[0]]
    held = samples[0][1]
    for t, x in samples[1:]:
        if abs(x - held) >= deadzone:
            held = x
        out.append((t, held))
    return out
