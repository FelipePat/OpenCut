import re
from pathlib import Path

from core.adapters.media.silence_detector import KeptSegment
from core.adapters.subtitles.ass_karaoke_builder import AssKaraokeBuilder
from core.domain.candidate import SubtitleOverride
from core.domain.enums import OutputFormat
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp


def test_ass_builder_generates_karaoke_lines(tmp_path: Path) -> None:
    transcript = Transcript(
        language="pt",
        segments=[TranscriptSegment(start=10.0, end=13.0, text="ola mundo teste")],
        words=[
            WordTimestamp(start=10.0, end=11.0, text="ola"),
            WordTimestamp(start=11.0, end=12.0, text="mundo"),
            WordTimestamp(start=12.0, end=13.0, text="teste"),
        ],
    )
    out = tmp_path / "clip.ass"
    builder = AssKaraokeBuilder()
    result = builder.build_for_clip(
        transcript=transcript,
        clip_start=10.0,
        clip_end=13.0,
        output_path=out,
        output_format=OutputFormat.VERTICAL_9_16,
        words_per_line=3,
    )

    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "[Events]" in content
    assert "Dialogue:" in content
    assert r"{\k" in content
    assert "ola" in content
    assert "mundo" in content
    assert result.line_count >= 1
    # clip-relative timing: should start at 0:00:00.00
    assert "0:00:00.00" in content


def test_ass_builder_remaps_words_after_jump_cut(tmp_path: Path) -> None:
    transcript = Transcript(
        language="pt",
        segments=[TranscriptSegment(start=10.0, end=13.0, text="ola mundo pausa teste final")],
        words=[
            WordTimestamp(start=10.0, end=10.5, text="ola"),
            WordTimestamp(start=10.5, end=11.0, text="mundo"),
            WordTimestamp(start=11.2, end=11.8, text="pausa"),
            WordTimestamp(start=12.0, end=12.5, text="teste"),
            WordTimestamp(start=12.5, end=13.0, text="final"),
        ],
    )
    kept = [
        KeptSegment(src_start=0.0, src_end=1.0, dst_start=0.0, dst_end=1.0),
        KeptSegment(src_start=2.0, src_end=3.0, dst_start=1.0, dst_end=2.0),
    ]
    out = tmp_path / "clip.ass"

    AssKaraokeBuilder().build_for_clip(
        transcript=transcript,
        clip_start=10.0,
        clip_end=13.0,
        output_path=out,
        kept_segments=kept,
        words_per_line=2,
    )

    content = out.read_text(encoding="utf-8")
    starts = re.findall(r"Dialogue: 0,(\d:\d\d:\d\d\.\d\d),", content)
    assert starts == ["0:00:00.00", "0:00:01.00"], starts
    assert "pausa" not in content
    assert "teste" in content and "final" in content


def test_ass_builder_applies_subtitle_override_after_jump_cut(tmp_path: Path) -> None:
    transcript = Transcript(
        language="pt",
        segments=[TranscriptSegment(start=10.0, end=13.0, text="ola mundo pausa teste final")],
        words=[
            WordTimestamp(start=10.0, end=10.5, text="ola"),
            WordTimestamp(start=10.5, end=11.0, text="mundo"),
            WordTimestamp(start=11.2, end=11.8, text="pausa"),
            WordTimestamp(start=12.0, end=12.5, text="teste"),
            WordTimestamp(start=12.5, end=13.0, text="final"),
        ],
    )
    kept = [
        KeptSegment(src_start=0.0, src_end=1.0, dst_start=0.0, dst_end=1.0),
        KeptSegment(src_start=2.0, src_end=3.0, dst_start=1.0, dst_end=2.0),
    ]
    out = tmp_path / "clip.ass"

    AssKaraokeBuilder().build_for_clip(
        transcript=transcript,
        clip_start=10.0,
        clip_end=13.0,
        output_path=out,
        kept_segments=kept,
        words_per_line=2,
        subtitle_overrides=[SubtitleOverride(source_start=12.0, text="teste corrigido")],
    )

    content = out.read_text(encoding="utf-8")
    plain = re.sub(r"\{\\k\d+\}", "", content)
    assert "teste corrigido" in plain
    assert "final" not in plain
    assert "ola mundo" in plain


def test_preview_cues_exposes_source_anchor_and_text() -> None:
    transcript = Transcript(
        language="pt",
        segments=[TranscriptSegment(start=10.0, end=13.0, text="ola mundo teste final")],
        words=[
            WordTimestamp(start=10.0, end=10.5, text="ola"),
            WordTimestamp(start=10.5, end=11.0, text="mundo"),
            WordTimestamp(start=12.0, end=12.5, text="teste"),
            WordTimestamp(start=12.5, end=13.0, text="final"),
        ],
    )

    cues = AssKaraokeBuilder().preview_cues(transcript, 10.0, 13.0, words_per_line=2)

    assert [cue["source_start"] for cue in cues] == [10.0, 12.0]
    assert [cue["text"] for cue in cues] == ["ola mundo", "teste final"]


def test_map_interval_splits_word_across_kept_segments() -> None:
    kept = [
        KeptSegment(src_start=0.0, src_end=1.0, dst_start=0.0, dst_end=1.0),
        KeptSegment(src_start=2.0, src_end=3.0, dst_start=1.0, dst_end=2.0),
    ]

    mapped = AssKaraokeBuilder._map_interval(0.5, 2.5, kept)

    assert mapped == [(0.5, 1.0), (1.0, 1.5)]
