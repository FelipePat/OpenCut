from pathlib import Path

from core.adapters.vision.peak_frame import (
    PeakFrameDetector,
    PeakSample,
    choose_peak,
)


def test_choose_peak_prefers_face_and_respects_window() -> None:
    samples = [
        PeakSample(t=9.0, face=1.0, motion=1.0),
        PeakSample(t=11.5, face=0.8, motion=0.2, brightness=0.5),
        PeakSample(t=12.5, face=0.0, motion=1.0, brightness=0.5),
        PeakSample(t=13.5, face=1.0, motion=1.0),
    ]

    result = choose_peak(
        samples,
        original_start=10.0,
        search_start=10.0,
        search_end=13.0,
    )

    assert result is not None
    assert result.peak_t == 11.5
    assert result.has_face is True
    assert result.original_start == 10.0
    assert result.search_start == 10.0
    assert result.search_end == 13.0


def test_choose_peak_returns_none_when_all_below_minimum() -> None:
    samples = [PeakSample(t=10.0, face=0.0, motion=0.0), PeakSample(t=11.0)]

    assert choose_peak(samples, original_start=10.0, search_start=10.0, search_end=12.0) is None


def test_choose_peak_penalizes_extreme_brightness() -> None:
    dark = PeakSample(t=10.5, face=0.25, motion=0.0, brightness=0.0)
    lit = PeakSample(t=11.5, face=0.25, motion=0.0, brightness=0.5)

    result = choose_peak(
        [dark, lit],
        original_start=10.0,
        search_start=10.0,
        search_end=12.0,
    )

    assert result is not None
    assert result.peak_t == 11.5


def test_detector_returns_none_for_missing_or_tiny_video(tmp_path: Path) -> None:
    detector = PeakFrameDetector()
    assert detector.detect(tmp_path / "missing.mp4", 0.0, 30.0) is None

    tiny = tmp_path / "tiny.mp4"
    tiny.write_bytes(b"fake")
    assert detector.detect(tiny, 0.0, 30.0) is None
