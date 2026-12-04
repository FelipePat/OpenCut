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
    assert any(window.signals.hook_density > 0 for window in scored)


def test_hook_density_rewards_numbers_claims_and_second_person() -> None:
    segments = [
        TranscriptSegment(
            start=0.0,
            end=10.0,
            text="3 erros que você nunca percebeu. Olha isso!",
        ),
        TranscriptSegment(start=10.0, end=20.0, text="Continuação"),
    ]
    words = [
        WordTimestamp(start=float(i), end=float(i) + 0.4, text="palavra") for i in range(0, 20, 2)
    ]
    transcript = Transcript(language="pt", duration_s=20.0, segments=segments, words=words)

    scored = score_windows(transcript, min_clip_s=10.0, max_clip_s=20.0)
    first = next(window for window in scored if abs(window.start) < 0.001)

    assert first.signals.hook_density >= 40
    assert first.signals.hook_density <= 100


def test_score_windows_without_segments_returns_empty() -> None:
    assert score_windows(Transcript(), min_clip_s=20.0, max_clip_s=75.0) == []


def test_duration_fit_penalizes_short_windows() -> None:
    from core.adapters.scoring.local_scorer import _duration_fit

    assert _duration_fit(20.0) < _duration_fit(25.0)
    assert _duration_fit(24.0) < 60.0
    assert _duration_fit(25.0) == 100.0
