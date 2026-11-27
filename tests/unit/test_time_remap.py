from core.adapters.media.silence_detector import KeptSegment
from core.utils.time_remap import remap_interval, timeline_duration


def test_remap_interval_without_kept_segments_is_identity() -> None:
    assert remap_interval(1.0, 2.0, None) == [(1.0, 2.0)]
    assert remap_interval(2.0, 2.0, None) == []


def test_remap_interval_drops_words_inside_cut_and_splits_spanning_words() -> None:
    kept = [
        KeptSegment(src_start=0.0, src_end=1.0, dst_start=0.0, dst_end=1.0),
        KeptSegment(src_start=2.0, src_end=4.0, dst_start=1.0, dst_end=3.0),
    ]

    assert remap_interval(1.2, 1.8, kept) == []
    assert remap_interval(0.5, 2.5, kept) == [(0.5, 1.0), (1.0, 1.5)]


def test_timeline_duration_uses_last_kept_segment() -> None:
    kept = [
        KeptSegment(src_start=0.0, src_end=1.0, dst_start=0.0, dst_end=1.0),
        KeptSegment(src_start=2.0, src_end=3.0, dst_start=1.0, dst_end=2.0),
    ]

    assert timeline_duration(kept, 10.0) == 2.0
    assert timeline_duration(None, 10.0) == 10.0
    assert timeline_duration([], 0.0) == 0.1
