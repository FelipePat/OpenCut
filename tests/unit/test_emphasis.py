from types import SimpleNamespace

from core.adapters.media.silence_detector import KeptSegment
from core.utils.emphasis import emphasis_windows, token_weight


def _word(start: float, end: float, text: str) -> SimpleNamespace:
    return SimpleNamespace(start=start, end=end, text=text)


def test_punctuation_and_length_raise_token_weight() -> None:
    assert token_weight("ok") == 1.0
    assert token_weight("impressionante!") > token_weight("impressionante")
    assert token_weight("ATENÇÃO") > token_weight("atenção")


def test_dense_speech_creates_limited_sorted_windows() -> None:
    words = [_word(i * 0.3, i * 0.3 + 0.25, "palavra!") for i in range(20)]

    windows = emphasis_windows(words, clip_start=0.0, clip_end=6.0, max_pulses=3)

    assert 1 <= len(windows) <= 3
    assert windows == sorted(windows, key=lambda window: window.start)
    assert all(0.0 <= window.start < window.end <= 6.0 for window in windows)
    assert all(0.0 <= window.score <= 1.0 for window in windows)


def test_kept_segments_move_emphasis_to_edited_timeline() -> None:
    kept = [
        KeptSegment(src_start=0.0, src_end=1.0, dst_start=0.0, dst_end=1.0),
        KeptSegment(src_start=5.0, src_end=6.0, dst_start=1.0, dst_end=2.0),
    ]
    words = [_word(5.0, 5.4, "Ênfase!"), _word(5.4, 5.8, "forte!")]

    windows = emphasis_windows(
        words, clip_start=0.0, clip_end=6.0, kept_segments=kept, max_pulses=2
    )

    assert windows
    assert all(window.start >= 0.5 for window in windows)
    assert all(window.end <= 2.0 for window in windows)


def test_no_words_means_no_zoom() -> None:
    assert emphasis_windows([], clip_start=0.0, clip_end=10.0) == []
