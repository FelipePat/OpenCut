from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.domain.compilation import CompilationClip
from core.domain.enums import OutputFormat
from core.domain.transcript import Transcript, WordTimestamp
from core.utils.paths import ensure_dir
from core.utils.time_remap import remap_interval
from core.utils.time_remap import timeline_duration as edited_timeline_duration
from core.utils.timecode import seconds_to_ass_timestamp


@dataclass
class AssBuildResult:
    ass_path: str
    line_count: int


class AssKaraokeBuilder:
    @staticmethod
    def _select_words(
        transcript: Transcript, clip_start: float, clip_end: float
    ) -> list[WordTimestamp]:
        selected: list[WordTimestamp] = []
        for w in transcript.words:
            if w.end <= clip_start or w.start >= clip_end:
                continue
            text = (w.text or "").strip()
            if not text:
                continue
            start = max(w.start, clip_start)
            end = min(w.end, clip_end)
            if end <= start:
                continue
            selected.append(
                WordTimestamp(
                    start=start,
                    end=end,
                    text=text,
                    confidence=w.confidence,
                    speaker=w.speaker,
                    source_start=w.source_start if w.source_start is not None else w.start,
                )
            )
        selected.sort(key=lambda x: (x.start, x.end))
        return selected

    @staticmethod
    def _words_from_segments(
        transcript: Transcript, clip_start: float, clip_end: float
    ) -> list[WordTimestamp]:
        words: list[WordTimestamp] = []
        for seg in transcript.segments:
            if seg.end <= clip_start or seg.start >= clip_end:
                continue
            text = (seg.text or "").strip()
            if not text:
                continue
            tokens = text.split()
            if not tokens:
                continue
            seg_start = max(seg.start, clip_start)
            seg_end = min(seg.end, clip_end)
            dur = max(0.1, seg_end - seg_start)
            step = dur / len(tokens)
            for i, tok in enumerate(tokens):
                ws = seg_start + i * step
                we = seg_start + (i + 1) * step
                words.append(WordTimestamp(start=ws, end=we, text=tok, source_start=ws))
        return words

    @staticmethod
    def _chunk_words(words: list[WordTimestamp], words_per_line: int) -> list[list[WordTimestamp]]:
        chunks: list[list[WordTimestamp]] = []
        current: list[WordTimestamp] = []
        for w in words:
            current.append(w)
            if len(current) >= words_per_line:
                chunks.append(current)
                current = []
        if current:
            chunks.append(current)
        return chunks

    @staticmethod
    def _timeline_duration(kept_segments: list[Any] | None, clip_duration: float) -> float:
        return edited_timeline_duration(kept_segments, clip_duration)

    def build_for_clip(
        self,
        transcript: Transcript,
        clip_start: float,
        clip_end: float,
        output_path: Path,
        output_format: OutputFormat = OutputFormat.VERTICAL_9_16,
        words_per_line: int = 3,
        style_name: str = "viral_karaoke",
        kept_segments: list[Any] | None = None,
        subtitle_overrides: list[Any] | None = None,
    ) -> AssBuildResult:
        ensure_dir(output_path.parent)
        clip_duration = max(0.1, clip_end - clip_start)
        words_abs = self._select_words(transcript, clip_start, clip_end)
        if not words_abs:
            words_abs = self._words_from_segments(transcript, clip_start, clip_end)

        words_rel = self._remap_words(words_abs, clip_start, kept_segments, clip_duration)
        timeline_duration = self._timeline_duration(kept_segments, clip_duration)

        chunks = self._chunk_words(words_rel, max(1, min(6, int(words_per_line or 3))))
        template = self._load_template(output_format, style_name)
        dialogue_lines = self._build_dialogue_lines(
            chunks,
            timeline_duration,
            output_format,
            style_name,
            subtitle_overrides=subtitle_overrides,
        )

        ass_text = self._replace_events(template, dialogue_lines)
        output_path.write_text(ass_text, encoding="utf-8")
        return AssBuildResult(ass_path=str(output_path), line_count=len(dialogue_lines))

    def build_for_timeline(
        self,
        transcript: Transcript,
        clips: list[CompilationClip],
        total_duration_s: float,
        output_path: Path,
        output_format: OutputFormat = OutputFormat.VERTICAL_9_16,
        words_per_line: int = 3,
        style_name: str = "viral_karaoke",
    ) -> AssBuildResult:
        """Build one ASS covering the whole compilation timeline."""
        ensure_dir(output_path.parent)
        chunks: list[list[WordTimestamp]] = []
        for clip in clips:
            clip_duration = max(0.1, clip.source_end - clip.source_start)
            words_abs = self._select_words(transcript, clip.source_start, clip.source_end)
            if not words_abs:
                words_abs = self._words_from_segments(
                    transcript, clip.source_start, clip.source_end
                )
            words_rel = self._remap_words(
                words_abs, clip.source_start, clip.kept_segments, clip_duration
            )
            for word in words_rel:
                word.start += clip.offset_s
                word.end += clip.offset_s
            chunks.extend(self._chunk_words(words_rel, max(1, min(6, int(words_per_line or 3)))))

        chunks.sort(key=lambda chunk: (chunk[0].start, chunk[0].end))
        template = self._load_template(output_format, style_name)
        dialogue_lines = self._build_dialogue_lines(
            chunks, max(0.1, total_duration_s), output_format, style_name
        )
        ass_text = self._replace_events(template, dialogue_lines)
        output_path.write_text(ass_text, encoding="utf-8")
        return AssBuildResult(ass_path=str(output_path), line_count=len(dialogue_lines))

    @staticmethod
    def _remap_words(
        words_abs: list[WordTimestamp],
        clip_start: float,
        kept_segments: list[Any] | None,
        clip_duration: float,
    ) -> list[WordTimestamp]:
        out: list[WordTimestamp] = []
        for w in words_abs:
            ws = max(0.0, w.start - clip_start)
            we = max(0.0, w.end - clip_start)
            ws = min(ws, clip_duration)
            we = min(max(we, ws), clip_duration)
            if we <= ws:
                continue

            if not kept_segments:
                out.append(
                    WordTimestamp(
                        start=ws,
                        end=we,
                        text=w.text,
                        confidence=w.confidence,
                        speaker=w.speaker,
                        source_start=w.source_start,
                    )
                )
                continue

            # map word to kept segments; split if spans? simple: map start/end, skip if in cut
            mapped = AssKaraokeBuilder._map_interval(ws, we, kept_segments)
            for ms, me in mapped:
                if me - ms >= 0.03:
                    out.append(
                        WordTimestamp(
                            start=ms,
                            end=me,
                            text=w.text,
                            confidence=w.confidence,
                            speaker=w.speaker,
                            source_start=w.source_start,
                        )
                    )

        out.sort(key=lambda x: (x.start, x.end))
        return out

    @staticmethod
    def _map_interval(
        start: float, end: float, kept_segments: list[Any]
    ) -> list[tuple[float, float]]:
        return remap_interval(start, end, kept_segments)

    @staticmethod
    def _load_template(output_format: OutputFormat, style_name: str) -> str:
        templates_dir = Path("templates/subtitles")
        try:
            from core.config import get_settings

            templates_dir = get_settings().templates_dir / "subtitles"
        except Exception:
            pass

        if output_format == OutputFormat.HORIZONTAL_16_9:
            candidates = [
                templates_dir / "horizontal.ass",
                Path("templates/subtitles/horizontal.ass"),
            ]
        else:
            name = "viral_short.ass"
            if style_name == "clean":
                name = "clean_short.ass"
            candidates = [templates_dir / name, Path(f"templates/subtitles/{name}")]

        for p in candidates:
            if p.exists():
                return p.read_text(encoding="utf-8")

        styles_format = (
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
            "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
            "MarginR, MarginV, Encoding\n"
        )
        events_format = (
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )
        if output_format == OutputFormat.HORIZONTAL_16_9:
            return (
                "[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n"
                "[V4+ Styles]\n"
                + styles_format
                + "Style: Default,Arial,52,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,"
                "-1,0,0,0,100,100,0,0,1,3,0,2,80,80,70,1\n\n"
                "[Events]\n" + events_format
            )
        return (
            "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
            "[V4+ Styles]\n"
            + styles_format
            + "Style: Viral,Arial,72,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,"
            "-1,0,0,0,100,100,0,0,1,4,1,2,80,80,320,1\n\n"
            "[Events]\n" + events_format
        )

    def _build_dialogue_lines(
        self,
        chunks: list[list[WordTimestamp]],
        timeline_duration: float,
        output_format: OutputFormat,
        style_name: str,
        subtitle_overrides: list[Any] | None = None,
    ) -> list[str]:
        style = self._pick_style(output_format, style_name)
        overrides = self._override_map(subtitle_overrides)
        lines: list[str] = []
        for chunk in chunks:
            if not chunk:
                continue
            line_start = max(0.0, chunk[0].start)
            line_end = max(line_start + 0.1, chunk[-1].end)
            line_start = min(line_start, timeline_duration)
            line_end = min(max(line_end, line_start + 0.1), timeline_duration)

            cue_key = self._cue_key(chunk)
            edited = overrides.get(cue_key) if cue_key is not None else None
            karaoke_text = (
                self._karaoke_text_from_text(edited, line_start, line_end)
                if edited is not None
                else self._karaoke_text(chunk, line_start, line_end)
            )
            if not karaoke_text:
                continue
            start_ts = seconds_to_ass_timestamp(line_start)
            end_ts = seconds_to_ass_timestamp(line_end)
            lines.append(f"Dialogue: 0,{start_ts},{end_ts},{style},,0,0,0,,{karaoke_text}")
        return lines

    def preview_cues(
        self,
        transcript: Transcript,
        clip_start: float,
        clip_end: float,
        words_per_line: int = 3,
    ) -> list[dict[str, Any]]:
        """Lista as linhas de legenda antes do render, para revisão na UI.

        O preview usa a linha do tempo do clipe sem jump cuts; os tempos finais
        podem encurtar depois da remontagem, mas a âncora `source_start` da
        primeira palavra de cada linha é a mesma usada no render.
        """
        words_abs = self._select_words(transcript, clip_start, clip_end)
        if not words_abs:
            words_abs = self._words_from_segments(transcript, clip_start, clip_end)
        chunks = self._chunk_words(words_abs, max(1, min(6, int(words_per_line or 3))))
        cues: list[dict[str, Any]] = []
        for index, chunk in enumerate(chunks):
            if not chunk:
                continue
            cues.append(
                {
                    "index": index,
                    "source_start": self._cue_key(chunk) or 0.0,
                    "start": round(max(0.0, chunk[0].start - clip_start), 3),
                    "end": round(max(0.0, chunk[-1].end - clip_start), 3),
                    "text": " ".join(word.text for word in chunk),
                }
            )
        return cues

    @staticmethod
    def _cue_key(chunk: list[WordTimestamp]) -> float | None:
        if not chunk:
            return None
        anchor = chunk[0].source_start
        if anchor is None:
            anchor = chunk[0].start
        return round(float(anchor), 2)

    @staticmethod
    def _override_map(overrides: list[Any] | None) -> dict[float, str]:
        mapped: dict[float, str] = {}
        for item in overrides or []:
            if isinstance(item, dict):
                source_start = item.get("source_start")
                text = item.get("text")
            else:
                source_start = getattr(item, "source_start", None)
                text = getattr(item, "text", None)
            if source_start is None or text is None:
                continue
            cleaned = " ".join(str(text).split())
            if cleaned:
                mapped[round(float(source_start), 2)] = cleaned
        return mapped

    def _karaoke_text_from_text(self, text: str, line_start: float, line_end: float) -> str:
        tokens = [token for token in str(text).split() if token]
        if not tokens:
            return ""
        total_cs = max(1, int(round((line_end - line_start) * 100)))
        weights = [max(1, len(token)) for token in tokens]
        total_weight = sum(weights)
        durations = [max(1, int(round(total_cs * weight / total_weight))) for weight in weights]
        durations[-1] = max(1, durations[-1] + (total_cs - sum(durations)))
        if sum(durations) != total_cs:
            durations[0] = max(1, durations[0] + (total_cs - sum(durations)))
        parts = [
            f"{{\\k{duration}}}{self._escape_ass_text(token)}"
            for token, duration in zip(tokens, durations, strict=True)
        ]
        return " ".join(parts)

    @staticmethod
    def _pick_style(output_format: OutputFormat, style_name: str) -> str:
        if output_format == OutputFormat.HORIZONTAL_16_9:
            return "Horizontal"
        if style_name == "clean":
            return "Clean"
        return "Viral"

    @staticmethod
    def _escape_ass_text(text: str) -> str:
        return (
            text.replace("\\", "\\\\")
            .replace("{", "(")
            .replace("}", ")")
            .replace("\n", " ")
            .strip()
        )

    def _karaoke_text(self, chunk: list[WordTimestamp], line_start: float, line_end: float) -> str:
        parts: list[str] = []
        for i, w in enumerate(chunk):
            ws = max(line_start, w.start)
            we = max(ws, w.end)
            dur_cs = max(1, int(round((we - ws) * 100)))
            token = self._escape_ass_text(w.text)
            if not token:
                continue
            if i == len(chunk) - 1 and we < line_end:
                dur_cs = max(dur_cs, int(round((line_end - ws) * 100)))
            parts.append(f"{{\\k{dur_cs}}}{token}")
        text = " ".join(parts).strip()
        while "  " in text:
            text = text.replace("  ", " ")
        return text

    @staticmethod
    def _replace_events(template: str, dialogue_lines: list[str]) -> str:
        lines = template.splitlines()
        out: list[str] = []
        in_events = False
        events_format_seen = False
        for line in lines:
            if line.strip().lower() == "[events]":
                in_events = True
                out.append(line)
                continue
            if (
                in_events
                and line.lower().startswith("format:")
                and "start" in line.lower()
                and "text" in line.lower()
            ):
                events_format_seen = True
                out.append(line)
                continue
            if in_events and events_format_seen:
                if line.lower().startswith("dialogue:") or line.lower().startswith("comment:"):
                    continue
                if line.strip() == "":
                    continue
                if line.startswith("["):
                    out.extend(dialogue_lines)
                    out.append("")
                    out.append(line)
                    in_events = False
                    events_format_seen = False
                continue
            out.append(line)
        if in_events and events_format_seen:
            out.extend(dialogue_lines)
        if not out or out[-1] != "":
            out.append("")
        return "\n".join(out)
