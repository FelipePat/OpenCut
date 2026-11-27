import re
from dataclasses import dataclass

from core.utils.subprocess_runner import run_command


@dataclass
class SilenceInterval:
    start: float
    end: float
    duration: float


@dataclass
class KeptSegment:
    src_start: float
    src_end: float
    dst_start: float
    dst_end: float

    @property
    def src_duration(self) -> float:
        return max(0.0, self.src_end - self.src_start)

    @property
    def dst_duration(self) -> float:
        return max(0.0, self.dst_end - self.dst_start)


class SilenceDetector:
    def detect(
        self,
        source_video: str,
        clip_start: float,
        clip_end: float,
        *,
        noise_db: float = -30.0,
        min_silence_s: float = 0.45,
    ) -> list[SilenceInterval]:
        ffmpeg = self._resolve_ffmpeg()
        duration = max(0.0, clip_end - clip_start)
        if duration <= 0:
            return []

        cmd = [
            ffmpeg,
            "-hide_banner",
            "-vn",
            "-ss",
            f"{clip_start:.3f}",
            "-i",
            source_video,
            "-t",
            f"{duration:.3f}",
            "-af",
            f"silencedetect=noise={noise_db}dB:d={min_silence_s}",
            "-f",
            "null",
            "-",
        ]
        result = run_command(cmd)
        # silencedetect writes to stderr
        text = (result.stderr or "") + "\n" + (result.stdout or "")
        return self._parse_silences(text, clip_duration=duration)

    @staticmethod
    def _resolve_ffmpeg() -> str:
        import shutil
        from pathlib import Path

        path = shutil.which("ffmpeg")
        if path:
            return path
        candidates = list(
            Path.home().glob("AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/**/ffmpeg.exe")
        )
        if candidates:
            return str(candidates[0])
        raise FileNotFoundError("ffmpeg não encontrado para detecção de silêncio.")

    @staticmethod
    def _parse_silences(text: str, clip_duration: float) -> list[SilenceInterval]:
        # Lines like: [silencedetect @ ...] silence_start: 1.23
        #             [silencedetect @ ...] silence_end: 2.34 | silence_duration: 1.11
        start_re = re.compile(r"silence_start:\s*([0-9]+(?:\.[0-9]+)?)")
        end_re = re.compile(
            r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)\s*\|\s*silence_duration:\s*([0-9]+(?:\.[0-9]+)?)"
        )

        pending_start: float | None = None
        intervals: list[SilenceInterval] = []
        for line in text.splitlines():
            m_start = start_re.search(line)
            m_end = end_re.search(line)
            if m_end:
                end = float(m_end.group(1))
                dur = float(m_end.group(2))
                start = pending_start if pending_start is not None else max(0.0, end - dur)
                pending_start = None
                start = max(0.0, min(start, clip_duration))
                end = max(0.0, min(end, clip_duration))
                if end > start:
                    intervals.append(SilenceInterval(start=start, end=end, duration=end - start))
            elif m_start:
                pending_start = float(m_start.group(1))

        if pending_start is not None:
            # silence extends to end of analyzed audio
            start = max(0.0, min(pending_start, clip_duration))
            end = clip_duration
            if end > start:
                intervals.append(SilenceInterval(start=start, end=end, duration=end - start))

        intervals.sort(key=lambda x: x.start)
        return intervals


def build_kept_segments(
    clip_duration: float,
    silences: list[SilenceInterval],
    *,
    padding_s: float = 0.10,
    min_keep_s: float = 0.25,
) -> list[KeptSegment]:
    """Build kept (non-silent) segments in clip-relative time, with padding around cuts."""
    clip_duration = max(0.0, float(clip_duration))
    if clip_duration <= 0:
        return []

    # Converte silêncios em cortes aplicando padding (encolhe o silêncio nos dois lados).
    cuts: list[tuple[float, float]] = []
    for s in silences:
        cut_start = max(0.0, s.start + padding_s)
        cut_end = min(clip_duration, s.end - padding_s)
        if cut_end > cut_start:
            cuts.append((cut_start, cut_end))

    if not cuts:
        return [
            KeptSegment(src_start=0.0, src_end=clip_duration, dst_start=0.0, dst_end=clip_duration)
        ]

    cuts.sort()
    # merge overlapping cuts
    merged: list[tuple[float, float]] = []
    for cs, ce in cuts:
        if not merged or cs > merged[-1][1]:
            merged.append((cs, ce))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], ce))

    # invert to kept segments
    kept_raw: list[tuple[float, float]] = []
    cursor = 0.0
    for cs, ce in merged:
        if cs - cursor >= min_keep_s:
            kept_raw.append((cursor, cs))
        cursor = max(cursor, ce)
    if clip_duration - cursor >= min_keep_s:
        kept_raw.append((cursor, clip_duration))

    if not kept_raw:
        # safety: keep whole clip
        return [
            KeptSegment(src_start=0.0, src_end=clip_duration, dst_start=0.0, dst_end=clip_duration)
        ]

    # build dst timeline
    kept: list[KeptSegment] = []
    dst_cursor = 0.0
    for ks, ke in kept_raw:
        ks = max(0.0, min(ks, clip_duration))
        ke = max(0.0, min(ke, clip_duration))
        if ke <= ks:
            continue
        dur = ke - ks
        kept.append(
            KeptSegment(src_start=ks, src_end=ke, dst_start=dst_cursor, dst_end=dst_cursor + dur)
        )
        dst_cursor += dur

    return kept or [
        KeptSegment(src_start=0.0, src_end=clip_duration, dst_start=0.0, dst_end=clip_duration)
    ]


def remap_time_to_kept(time_s: float, kept_segments: list[KeptSegment]) -> float | None:
    """Map a source clip-relative time to destination time. Returns None if time falls in cut."""
    for seg in kept_segments:
        if seg.src_start <= time_s <= seg.src_end:
            offset = time_s - seg.src_start
            return seg.dst_start + offset
    # if not inside any kept segment, snap to nearest boundary
    if not kept_segments:
        return None
    if time_s < kept_segments[0].src_start:
        return kept_segments[0].dst_start
    if time_s > kept_segments[-1].src_end:
        return kept_segments[-1].dst_end
    # inside a cut - find nearest kept edge
    best: float | None = None
    best_dist = float("inf")
    for seg in kept_segments:
        for edge_src, edge_dst in ((seg.src_start, seg.dst_start), (seg.src_end, seg.dst_end)):
            dist = abs(time_s - edge_src)
            if dist < best_dist:
                best_dist = dist
                best = edge_dst
    return best


def total_kept_duration(kept_segments: list[KeptSegment], fallback: float) -> float:
    if not kept_segments:
        return fallback
    return max(fallback if not kept_segments else 0.0, kept_segments[-1].dst_end)
