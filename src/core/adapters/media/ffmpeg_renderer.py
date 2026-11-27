import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from core.domain.enums import OutputFormat
from core.utils.paths import ensure_dir
from core.utils.subprocess_runner import run_command


@dataclass
class CropKeyframe:
    t: float
    cx: float
    cy: float = 0.5


@dataclass
class KeptSegment:
    src_start: float
    src_end: float
    dst_start: float
    dst_end: float


@dataclass
class RenderOutputs:
    video_path: Path
    ass_path: Path
    srt_path: Path
    metadata_json_path: Path
    metadata_txt_path: Path
    thumbnail_path: Path | None
    ffmpeg_log_path: Path
    jump_cut_applied: bool = False
    auto_crop_applied: bool = False


class FFmpegRenderer:
    def render_clip(
        self,
        *,
        source_video: Path,
        clip_start: float,
        clip_end: float,
        ass_path: Path,
        srt_path: Path,
        output_dir: Path,
        output_format: OutputFormat,
        candidate_id: str,
        title: str,
        description: str,
        hashtags: list[str],
        kept_segments: list[KeptSegment] | None = None,
        crop_keyframes: list[CropKeyframe] | None = None,
        auto_crop_enabled: bool = False,
    ) -> RenderOutputs:
        if not source_video.exists():
            raise FileNotFoundError(f"Vídeo fonte não encontrado: {source_video}")
        if clip_end <= clip_start:
            raise ValueError("Intervalo de clipe inválido.")
        if not ass_path.exists():
            raise FileNotFoundError(f"Arquivo ASS não encontrado: {ass_path}")

        ffmpeg = self._resolve_ffmpeg()
        ensure_dir(output_dir)

        clip_duration = max(0.1, clip_end - clip_start)
        segments = self._normalize_segments(kept_segments, clip_duration)
        jump_cut_applied = len(segments) > 1 or not (
            len(segments) == 1
            and abs(segments[0].src_start) < 0.01
            and abs(segments[0].src_end - clip_duration) < 0.01
        )
        use_crop = bool(
            auto_crop_enabled and crop_keyframes and output_format == OutputFormat.VERTICAL_9_16
        )

        video_path = output_dir / f"{candidate_id}.mp4"
        log_path = output_dir / f"{candidate_id}.ffmpeg.log"
        metadata_json_path = output_dir / f"{candidate_id}.metadata.json"
        metadata_txt_path = output_dir / f"{candidate_id}.metadata.txt"
        thumbnail_path = output_dir / f"{candidate_id}.jpg"

        cmd = self._build_command(
            ffmpeg=ffmpeg,
            source_video=source_video,
            clip_start=clip_start,
            clip_duration=clip_duration,
            segments=segments,
            output_format=output_format,
            ass_path=ass_path,
            crop_keyframes=crop_keyframes if use_crop else None,
            video_path=video_path,
        )

        result = run_command(cmd)
        log_path.write_text(
            "$ "
            + " ".join(cmd)
            + "\n\nSTDOUT:\n"
            + result.stdout
            + "\n\nSTDERR:\n"
            + result.stderr,
            encoding="utf-8",
        )
        if result.returncode != 0 or not video_path.exists():
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"FFmpeg falhou ao renderizar {candidate_id}: {detail}")

        output_duration = segments[-1].dst_end if segments else clip_duration
        thumb_ok = self._generate_thumbnail(ffmpeg, video_path, thumbnail_path)
        thumb_out = thumbnail_path if thumb_ok else None

        meta = {
            "candidate_id": candidate_id,
            "title": title,
            "description": description,
            "hashtags": hashtags,
            "format": str(getattr(output_format, "value", output_format)),
            "start_s": clip_start,
            "end_s": clip_end,
            "source_duration_s": clip_duration,
            "duration_s": output_duration,
            "jump_cut_applied": jump_cut_applied,
            "auto_crop_applied": use_crop,
            "video_path": str(video_path),
            "ass_path": str(ass_path),
            "srt_path": str(srt_path),
            "thumbnail_path": str(thumb_out) if thumb_out else None,
        }
        metadata_json_path.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        metadata_txt_path.write_text(self._metadata_txt(meta), encoding="utf-8")

        return RenderOutputs(
            video_path=video_path,
            ass_path=ass_path,
            srt_path=srt_path,
            metadata_json_path=metadata_json_path,
            metadata_txt_path=metadata_txt_path,
            thumbnail_path=thumb_out,
            ffmpeg_log_path=log_path,
            jump_cut_applied=jump_cut_applied,
            auto_crop_applied=use_crop,
        )

    def _build_command(
        self,
        *,
        ffmpeg: str,
        source_video: Path,
        clip_start: float,
        clip_duration: float,
        segments: list[KeptSegment],
        output_format: OutputFormat,
        ass_path: Path,
        crop_keyframes: list[CropKeyframe] | None,
        video_path: Path,
    ) -> list[str]:
        base = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{clip_start:.3f}",
            "-i",
            str(source_video),
            "-t",
            f"{clip_duration:.3f}",
        ]

        filter_complex = self._build_filter_complex(
            segments=segments,
            output_format=output_format,
            ass_path=ass_path,
            crop_keyframes=crop_keyframes,
        )

        return base + [
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(video_path),
        ]

    def _build_filter_complex(
        self,
        *,
        segments: list[KeptSegment],
        output_format: OutputFormat,
        ass_path: Path,
        crop_keyframes: list[CropKeyframe] | None,
    ) -> str:
        if not segments:
            segments = [KeptSegment(src_start=0.0, src_end=0.1, dst_start=0.0, dst_end=0.1)]

        video_filters: list[str] = []
        audio_filters: list[str] = []
        concat_inputs: list[str] = []

        for i, seg in enumerate(segments):
            s = max(0.0, seg.src_start)
            e = max(s + 0.01, seg.src_end)
            vlabel = f"v{i}"
            alabel = f"a{i}"

            vf = self._segment_video_filter(
                output_format=output_format, crop_keyframes=crop_keyframes
            )
            video_filters.append(
                f"[0:v]trim=start={s:.3f}:end={e:.3f},{vf},setpts=PTS-STARTPTS[{vlabel}]"
            )
            audio_filters.append(
                f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[{alabel}]"
            )
            concat_inputs.append(f"[{vlabel}][{alabel}]")

        n = len(segments)
        concat = "".join(concat_inputs) + f"concat=n={n}:v=1:a=1[vcat][aout]"
        sub_filter = f"subtitles='{self._escape_filter_path(ass_path)}'"
        final_v = f"[vcat]{sub_filter}[vout]"

        return ";".join(video_filters + audio_filters + [concat, final_v])

    def _segment_video_filter(
        self, *, output_format: OutputFormat, crop_keyframes: list[CropKeyframe] | None
    ) -> str:
        if output_format == OutputFormat.VERTICAL_9_16:
            crop = self._vertical_crop_filter(crop_keyframes)
            return f"{crop},scale=1080:1920:flags=lanczos"
        return (
            "scale=1920:1080:force_original_aspect_ratio=decrease,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black"
        )

    @staticmethod
    def _escape_filter_expr(expr: str) -> str:
        # ffmpeg filtergraph: commas separate filters/args; escape commas inside expressions
        return expr.replace(",", "\\,")

    def _vertical_crop_filter(self, crop_keyframes: list[CropKeyframe] | None) -> str:
        # crop to 9:16 based on input height (landscape source expected)
        crop_w = self._escape_filter_expr("min(iw,ih*9/16)")
        crop_h = self._escape_filter_expr("min(ih,iw*16/9)")
        if not crop_keyframes:
            x_expr = "(iw-ow)/2"
        else:
            x_expr = self._escape_filter_expr(self._build_crop_x_expression(crop_keyframes))
        y_expr = "(ih-oh)/2"
        return f"crop={crop_w}:{crop_h}:{x_expr}:{y_expr}"

    @staticmethod
    def _build_crop_x_expression(keyframes: list[CropKeyframe]) -> str:
        """Build ffmpeg expression for crop x (clip-relative t) from normalized cx keyframes."""
        if not keyframes:
            return "(iw-ow)/2"
        kfs = sorted(keyframes, key=lambda k: k.t)
        # dedupe by t
        dedup: list[CropKeyframe] = []
        for k in kfs:
            if not dedup or abs(k.t - dedup[-1].t) > 1e-3:
                dedup.append(k)
            else:
                dedup[-1] = k
        kfs = dedup
        if len(kfs) == 1:
            cx = min(1.0, max(0.0, kfs[0].cx))
            return f"clip({cx}*iw-ow/2,0,iw-ow)"

        # piecewise linear interpolation: for interval [t0,t1], cx = c0 + (c1-c0)*(t-t0)/(t1-t0)
        def interp_expr(a: CropKeyframe, b: CropKeyframe) -> str:
            c0 = min(1.0, max(0.0, a.cx))
            c1 = min(1.0, max(0.0, b.cx))
            dt = max(1e-3, b.t - a.t)
            if abs(c1 - c0) < 1e-6:
                return f"{c0:.6f}"
            # c0 + (c1-c0)*(t-t0)/dt
            return f"({c0:.6f}+{(c1 - c0):.6f}*(t-{a.t:.3f})/{dt:.3f})"

        # build nested if from right to left
        expr = interp_expr(kfs[-2], kfs[-1])
        expr = f"clip({expr}*iw-ow/2,0,iw-ow)"  # last interval default
        # wrap intervals
        for i in range(len(kfs) - 2, -1, -1):
            a, b = kfs[i], kfs[i + 1]
            seg = interp_expr(a, b)
            expr = f"if(lt(t,{b.t:.3f}),clip({seg}*iw-ow/2,0,iw-ow),{expr})"
        # clamp before first
        c0 = min(1.0, max(0.0, kfs[0].cx))
        expr = f"if(lt(t,{kfs[0].t:.3f}),clip({c0:.6f}*iw-ow/2,0,iw-ow),{expr})"
        return expr

    @staticmethod
    def _normalize_segments(
        kept_segments: list[KeptSegment] | None, clip_duration: float
    ) -> list[KeptSegment]:
        if not kept_segments:
            return [
                KeptSegment(
                    src_start=0.0, src_end=clip_duration, dst_start=0.0, dst_end=clip_duration
                )
            ]
        segs: list[KeptSegment] = []
        for s in kept_segments:
            ss = max(0.0, min(float(s.src_start), clip_duration))
            se = max(0.0, min(float(s.src_end), clip_duration))
            if se - ss < 0.05:
                continue
            dst_start = segs[-1].dst_end if segs else 0.0
            dst_end = dst_start + (se - ss)
            segs.append(KeptSegment(src_start=ss, src_end=se, dst_start=dst_start, dst_end=dst_end))
        return segs or [
            KeptSegment(src_start=0.0, src_end=clip_duration, dst_start=0.0, dst_end=clip_duration)
        ]

    @staticmethod
    def _resolve_ffmpeg() -> str:
        path = shutil.which("ffmpeg")
        if path:
            return path
        candidates = list(
            Path.home().glob("AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/**/ffmpeg.exe")
        )
        if candidates:
            return str(candidates[0])
        raise FileNotFoundError(
            "ffmpeg não encontrado. Instale FFmpeg e garanta que esteja no PATH."
        )

    @staticmethod
    def _escape_filter_path(path: Path) -> str:
        p = path.resolve().as_posix()
        p = p.replace("\\", "/")
        p = p.replace(":", r"\:")
        p = p.replace("'", r"'\\''")
        p = p.replace("[", r"\[")
        p = p.replace("]", r"\]")
        return p

    @staticmethod
    def _generate_thumbnail(ffmpeg: str, rendered_video: Path, out: Path) -> bool:
        # take frame from rendered output (already cropped/jump-cut) at 20%
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(rendered_video),
            "-vf",
            "select=eq(n\\,0)",
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(out),
        ]
        result = run_command(cmd)
        if result.returncode == 0 and out.exists():
            return True
        # fallback: first frame without select
        cmd2 = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(rendered_video),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(out),
        ]
        result2 = run_command(cmd2)
        return result2.returncode == 0 and out.exists()

    @staticmethod
    def _metadata_txt(meta: dict) -> str:
        tags = " ".join(meta.get("hashtags") or [])
        return (
            f"Título: {meta.get('title', '')}\n"
            f"Descrição: {meta.get('description', '')}\n"
            f"Hashtags: {tags}\n"
            f"Formato: {meta.get('format', '')}\n"
            f"Início: {meta.get('start_s')}\n"
            f"Fim: {meta.get('end_s')}\n"
            f"Duração: {meta.get('duration_s')}\n"
        )
