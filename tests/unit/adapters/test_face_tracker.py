from pathlib import Path

from core.adapters.vision.face_tracker import CropKeyframe, FaceTracker


def test_smooth_keyframes_reduces_jitter():
    tracker = FaceTracker()
    kfs = [
        CropKeyframe(t=0.0, cx=0.2, cy=0.5),
        CropKeyframe(t=0.5, cx=0.8, cy=0.5),
        CropKeyframe(t=1.0, cx=0.2, cy=0.5),
        CropKeyframe(t=1.5, cx=0.8, cy=0.5),
        CropKeyframe(t=2.0, cx=0.5, cy=0.5),
    ]
    smoothed = tracker._smooth(kfs, window=3)
    assert len(smoothed) == 5
    # middle points should be pulled toward average, not extreme
    assert 0.2 < smoothed[1].cx < 0.8
    assert 0.2 < smoothed[2].cx < 0.8


def test_fill_to_timeline_holds_nearest_detection():
    detections = [
        CropKeyframe(t=0.0, cx=0.2, cy=0.5),
        CropKeyframe(t=1.0, cx=0.8, cy=0.5),
    ]

    filled = FaceTracker._fill_to_timeline(detections, clip_duration=2.0, sample_fps=2.0)

    assert filled[0].t == 0.0
    assert filled[-1].t == 2.0
    assert all(0.0 <= k.cx <= 1.0 for k in filled)


def test_save_load_crop_path_roundtrip(tmp_path: Path) -> None:
    tracker = FaceTracker()
    keyframes = [CropKeyframe(t=0.0, cx=0.3, cy=0.4), CropKeyframe(t=0.5, cx=0.7, cy=0.5)]
    path = tmp_path / "analysis" / "clip_001.crop_path.json"

    tracker.save_crop_path(keyframes, path)
    loaded = tracker.load_crop_path(path)

    assert path.exists()
    assert [k.cx for k in loaded] == [0.3, 0.7]
    assert [k.t for k in loaded] == [0.0, 0.5]


def test_detect_crop_path_returns_none_without_faces(monkeypatch) -> None:
    tracker = FaceTracker()
    monkeypatch.setattr(
        tracker,
        "_sample_frames",
        lambda *args, **kwargs: [(0.0, object())],
    )
    monkeypatch.setattr(tracker, "_detect_face_center", lambda frame: None)

    assert tracker.detect_crop_path("video.mp4", 0.0, 2.0) is None


def test_detect_crop_path_uses_configured_sampling_and_smoothing(monkeypatch) -> None:
    tracker = FaceTracker()
    captured: dict[str, object] = {}

    def fake_sample(source, clip_start, clip_end, *, sample_fps):
        captured["sample_fps"] = sample_fps
        return [(0.0, object()), (0.5, object())]

    monkeypatch.setattr(tracker, "_sample_frames", fake_sample)
    monkeypatch.setattr(tracker, "_detect_face_center", lambda frame: (0.5, 0.5))

    keyframes = tracker.detect_crop_path(
        "video.mp4",
        10.0,
        12.0,
        sample_fps=4.0,
        smooth_window=3,
    )

    assert captured["sample_fps"] == 4.0
    assert keyframes is not None
    assert all(0.0 <= k.t <= 2.0 for k in keyframes)


def test_build_crop_x_expression_single_keyframe():
    from core.adapters.media.ffmpeg_renderer import CropKeyframe as CK
    from core.adapters.media.ffmpeg_renderer import FFmpegRenderer

    expr = FFmpegRenderer._build_crop_x_expression([CK(t=0.0, cx=0.5)])
    assert "clip(" in expr
    assert "0.5" in expr
