"""Helpers to map clip-relative source intervals onto the edited timeline.

Both subtitle builders (ASS and SRT) must use the same mapping so that text
stays in sync with the video produced by FFmpeg after jump cuts.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class KeptSegmentLike(Protocol):
    src_start: float
    src_end: float
    dst_start: float
    dst_end: float


def remap_interval(
    start: float,
    end: float,
    kept_segments: Sequence[KeptSegmentLike] | None,
) -> list[tuple[float, float]]:
    """Map an interval from clip-relative source time to output timeline.

    Intervals that fall entirely inside a cut are dropped. An interval that
    spans multiple kept segments is split into one output interval per segment.
    With no kept segments, the source timeline is returned unchanged.
    """
    if not kept_segments:
        return [(start, end)] if end > start else []

    mapped: list[tuple[float, float]] = []
    for seg in kept_segments:
        src_start = float(seg.src_start)
        src_end = float(seg.src_end)
        dst_start = float(seg.dst_start)
        dst_end = float(seg.dst_end)

        overlap_start = max(start, src_start)
        overlap_end = min(end, src_end)
        if overlap_end <= overlap_start:
            continue

        src_duration = max(1e-6, src_end - src_start)
        out_start = dst_start + (overlap_start - src_start) * (dst_end - dst_start) / src_duration
        out_end = dst_start + (overlap_end - src_start) * (dst_end - dst_start) / src_duration
        if out_end > out_start:
            mapped.append((out_start, out_end))
    return mapped


def timeline_duration(
    kept_segments: Sequence[KeptSegmentLike] | None, clip_duration: float
) -> float:
    """Return the duration of the edited timeline."""
    if not kept_segments:
        return max(0.1, clip_duration)
    try:
        return max(0.1, float(kept_segments[-1].dst_end))
    except (AttributeError, TypeError, ValueError):
        return max(0.1, clip_duration)
