from core.adapters.media.silence_detector import (
    SilenceDetector,
    SilenceInterval,
    build_kept_segments,
    remap_time_to_kept,
)


def test_parse_silences_from_ffmpeg_output():
    text = """
    [silencedetect @ 0x1] silence_start: 1.0
    [silencedetect @ 0x1] silence_end: 2.0 | silence_duration: 1.0
    [silencedetect @ 0x1] silence_start: 5.5
    [silencedetect @ 0x1] silence_end: 6.2 | silence_duration: 0.7
    """
    silences = SilenceDetector._parse_silences(text, clip_duration=10.0)
    assert len(silences) == 2
    assert silences[0].start == 1.0
    assert silences[0].end == 2.0
    assert abs(silences[1].duration - 0.7) < 1e-6


def test_parse_silence_without_end_extends_to_clip_end():
    text = "[silencedetect @ 0x1] silence_start: 3.0"
    silences = SilenceDetector._parse_silences(text, clip_duration=5.0)

    assert len(silences) == 1
    assert silences[0].start == 3.0
    assert silences[0].end == 5.0


def test_build_kept_segments_removes_silence_with_padding():
    silences = [SilenceInterval(start=2.0, end=3.0, duration=1.0)]
    kept = build_kept_segments(10.0, silences, padding_s=0.1, min_keep_s=0.1)
    # silence 2.0-3.0 with 0.1 padding => cut 2.1-2.9, keep 0-2.1 and 2.9-10
    assert len(kept) == 2
    assert kept[0].src_start == 0.0
    assert abs(kept[0].src_end - 2.1) < 1e-6
    assert abs(kept[1].src_start - 2.9) < 1e-6
    assert kept[1].src_end == 10.0
    assert abs(kept[1].dst_start - kept[0].dst_duration) < 1e-6


def test_build_kept_segments_merges_overlapping_silences():
    silences = [
        SilenceInterval(start=1.0, end=2.0, duration=1.0),
        SilenceInterval(start=1.8, end=3.0, duration=1.2),
    ]

    kept = build_kept_segments(5.0, silences, padding_s=0.0, min_keep_s=0.1)

    assert len(kept) == 2
    assert kept[0].src_end == 1.0
    assert kept[1].src_start == 3.0


def test_build_kept_segments_keeps_all_when_cuts_too_small():
    silences = [SilenceInterval(start=0.5, end=0.6, duration=0.1)]

    kept = build_kept_segments(3.0, silences, padding_s=0.1, min_keep_s=0.5)

    assert len(kept) == 1
    assert kept[0].src_end == 3.0


def test_remap_time_to_kept():
    silences = [SilenceInterval(start=2.0, end=3.0, duration=1.0)]
    kept = build_kept_segments(10.0, silences, padding_s=0.0, min_keep_s=0.1)
    # keeps 0-2 and 3-10, dst 0-2 and 2-9
    assert remap_time_to_kept(1.0, kept) == 1.0
    mapped = remap_time_to_kept(4.0, kept)
    assert mapped is not None
    assert abs(mapped - 3.0) < 1e-6
    # time inside a cut snaps to the nearest kept edge
    assert remap_time_to_kept(2.6, kept) == 2.0
