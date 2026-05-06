from scenedetect import open_video, SceneManager
from scenedetect.detectors import ContentDetector


def detect_scenes(video_path: str, threshold: float = 27.0) -> list[tuple[float, float]]:
    """
    Deteksi scene boundaries pake PySceneDetect (CPU-based).
    Return list of (start_sec, end_sec) tuples.
    """
    video = open_video(video_path)
    scene_manager = SceneManager()
    scene_manager.add_detector(ContentDetector(threshold=threshold))
    scene_manager.detect_scenes(video)

    scene_list = scene_manager.get_scene_list()
    scenes = [
        (scene[0].get_seconds(), scene[1].get_seconds())
        for scene in scene_list
    ]
    return scenes


def snap_to_scene(
    start: float,
    end: float,
    scenes: list[tuple[float, float]],
    tolerance: float = 2.0,
) -> tuple[float, float]:
    """
    Snap highlight start/end ke scene boundary terdekat.
    Kalau tidak ada scene, return original timestamps.
    """
    if not scenes:
        return start, end

    def nearest_boundary(t: float, boundaries: list[float]) -> float:
        closest = min(boundaries, key=lambda b: abs(b - t))
        return closest if abs(closest - t) <= tolerance else t

    boundaries = []
    for s, e in scenes:
        boundaries.extend([s, e])

    snapped_start = nearest_boundary(start, boundaries)
    snapped_end = nearest_boundary(end, boundaries)

    if snapped_end <= snapped_start:
        snapped_end = end

    return snapped_start, snapped_end
