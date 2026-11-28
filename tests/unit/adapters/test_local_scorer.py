from core.adapters.scoring.local_scorer import build_windows, score_windows
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp


def _transcript() -> Transcript:
    segments = [
        TranscriptSegment(
            start=float(i),
            end=float(i + 10),
            text=f"Segmento {i}",
        )
        for i in range(0, 120, 10)
    ]
    segments[1].text = "Por que isso acontece?"
    words = [
        WordTimestamp(start=float(i) + offset, end=float(i) + offset + 0.4, text="palavra")
        for i in range(0, 120, 10)
        for offset in (0.0, 0.5, 1.0, 1.5, 2.0)
    ]
    return Transcript(language="pt", duration_s=120.0, segments=segments, words=words)


def test_build_windows_respects_duration_bounds() -> None:
    windows = build_windows(_transcript(), min_clip_s=20.0, max_clip_s=75.0)

    assert windows
    assert all(20.0 <= end - start <= 75.0 for start, end in windows)
    assert len(windows) == len(set(windows))


def test_score_windows_sorts_by_local_score() -> None:
    scored = score_windows(_transcript(), min_clip_s=20.0, max_clip_s=75.0)

    assert scored
    assert [window.local_score for window in scored] == sorted(
        (window.local_score for window in scored), reverse=True
    )
    assert all(0 <= window.local_score <= 100 for window in scored)
    assert all(0 <= window.signals.speech_density <= 100 for window in scored)
    assert any(window.signals.hook_strength > 0 for window in scored)


def test_score_windows_without_segments_returns_empty() -> None:
    assert score_windows(Transcript(), min_clip_s=20.0, max_clip_s=75.0) == []
