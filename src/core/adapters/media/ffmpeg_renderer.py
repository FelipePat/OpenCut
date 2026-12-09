import json
import logging
from dataclasses import dataclass
from pathlib import Path

from core.domain.compilation import CompilationPlan, CompilationTransition
from core.domain.enums import OutputFormat
from core.utils.paths import ensure_dir, resolve_ffmpeg
from core.utils.subprocess_runner import run_command

logger = logging.getLogger(__name__)


@dataclass
class CropKeyframe:
    t: float
    cx: float
    cy: float = 0.5


@dataclass
class ZoomPulse:
    """Janela de punch-in suave: `strength` é o zoom extra (0.05 = +5%)."""

    start: float
    end: float
    strength: float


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
    audio_normalized: bool = False
    commentary_applied: bool = False
    provenance_digest: str | None = None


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
        crop_x_override: float | None = None,
        crop_vertical_bias: float = 0.0,
        zoom_pulses: list[ZoomPulse] | None = None,
        auto_crop_enabled: bool = False,
        normalize_audio: bool = False,
        target_lufs: float = -14.0,
        true_peak: float = -1.0,
        lra: float = 11.0,
        provenance_digest: str | None = None,
        commentary_path: Path | None = None,
        commentary_delay_s: float = 0.0,
        commentary_volume: float = 1.0,
        editorial_headline: str | None = None,
        source_credit: str | None = None,
        visual_editorial_enabled: bool = True,
    ) -> RenderOutputs:
        if not source_video.exists():
            raise FileNotFoundError(f"Vídeo fonte não encontrado: {source_video}")
        if clip_end <= clip_start:
            raise ValueError("Intervalo de clipe inválido.")
        if not ass_path.exists():
            raise FileNotFoundError(f"Arquivo ASS não encontrado: {ass_path}")

        # Fase 5 — comentário humano/externo opcional (commentary.wav); sem TTS por padrão.
        commentary_applied = False
        if commentary_path is not None:
            if commentary_path.exists():
                commentary_applied = True
            else:
                logger.warning(
                    "commentary.wav não encontrado (%s); renderizando sem comentário.",
                    commentary_path,
                )
                commentary_path = None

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
            crop_x_override=crop_x_override,
            crop_vertical_bias=crop_vertical_bias,
            zoom_pulses=zoom_pulses,
            video_path=video_path,
            normalize_audio=normalize_audio,
            target_lufs=target_lufs,
            true_peak=true_peak,
            lra=lra,
            provenance_digest=provenance_digest,
            commentary_path=commentary_path if commentary_applied else None,
            commentary_delay_s=commentary_delay_s,
            commentary_volume=commentary_volume,
            editorial_headline=editorial_headline,
            source_credit=source_credit,
            visual_editorial_enabled=visual_editorial_enabled,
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
            "audio_normalized": normalize_audio,
            "audio_target_lufs": target_lufs if normalize_audio else None,
            "commentary_applied": commentary_applied,
            "commentary_synthetic": False,
            "provenance_digest": provenance_digest,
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
            audio_normalized=normalize_audio,
            commentary_applied=commentary_applied,
            provenance_digest=provenance_digest,
        )

    def render_compilation(
        self,
        *,
        plan: CompilationPlan,
        ass_path: Path,
        srt_path: Path,
        output_dir: Path,
        candidate_id: str = "compilation",
        provenance_digest: str | None = None,
    ) -> RenderOutputs:
        """Concatenate already rendered clips into one long-form video."""
        if len(plan.clips) < 2:
            raise ValueError("Compilação requer ao menos dois clipes renderizados.")
        for clip in plan.clips:
            if not clip.video_path.exists():
                raise FileNotFoundError(f"Vídeo do clipe não encontrado: {clip.video_path}")

        ffmpeg = self._resolve_ffmpeg()
        out_dir = ensure_dir(output_dir)
        video_path = out_dir / f"{candidate_id}.mp4"
        log_path = out_dir / f"{candidate_id}.ffmpeg.log"
        metadata_json_path = out_dir / f"{candidate_id}.metadata.json"
        metadata_txt_path = out_dir / f"{candidate_id}.metadata.txt"
        thumbnail_path = out_dir / f"{candidate_id}.jpg"

        cmd = self._build_compilation_command(ffmpeg, plan, video_path, out_dir, provenance_digest)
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
            raise RuntimeError(f"FFmpeg falhou ao compilar vídeo longo: {detail}")

        thumb_ok = self._generate_thumbnail(ffmpeg, video_path, thumbnail_path)
        thumb_out = thumbnail_path if thumb_ok else None

        meta = {
            "kind": "compilation",
            "candidate_id": candidate_id,
            "title": f"Compilação — {len(plan.clips)} cortes",
            "description": "Compilação de cortes aprovados ordenada para retenção.",
            "hashtags": [],
            "format": str(getattr(plan.format, "value", plan.format)),
            "strategy": plan.strategy,
            "transition": str(getattr(plan.transition, "value", plan.transition)),
            "transition_s": plan.transition_s,
            "order": plan.order,
            "chapters": [chapter.model_dump() for chapter in plan.chapters],
            "duration_s": plan.total_duration_s,
            "provenance_digest": provenance_digest,
            "video_path": str(video_path),
            "ass_path": str(ass_path),
            "srt_path": str(srt_path),
            "thumbnail_path": str(thumb_out) if thumb_out else None,
        }
        metadata_json_path.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        metadata_txt_path.write_text(self._compilation_metadata_txt(meta), encoding="utf-8")

        return RenderOutputs(
            video_path=video_path,
            ass_path=ass_path,
            srt_path=srt_path,
            metadata_json_path=metadata_json_path,
            metadata_txt_path=metadata_txt_path,
            thumbnail_path=thumb_out,
            ffmpeg_log_path=log_path,
            provenance_digest=provenance_digest,
        )

    def _build_compilation_command(
        self,
        ffmpeg: str,
        plan: CompilationPlan,
        video_path: Path,
        output_dir: Path,
        provenance_digest: str | None = None,
    ) -> list[str]:
        watermark = (
            ["-metadata", f"comment=OpenCut provenance {provenance_digest}"]
            if provenance_digest
            else []
        )
        if plan.transition == CompilationTransition.CUT:
            list_path = output_dir / "compilation.concat.txt"
            lines = []
            for clip in plan.clips:
                escaped = clip.video_path.resolve().as_posix().replace("'", r"'\''")
                lines.append(f"file '{escaped}'\n")
            list_path.write_text("".join(lines), encoding="utf-8")
            return [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_path),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                *watermark,
                str(video_path),
            ]

        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
        for clip in plan.clips:
            cmd.extend(["-i", str(clip.video_path)])
        cmd.extend(
            [
                "-filter_complex",
                self._build_compilation_filter_complex(plan),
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
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                *watermark,
                str(video_path),
            ]
        )
        return cmd

    @staticmethod
    def _build_compilation_filter_complex(plan: CompilationPlan) -> str:
        filters: list[str] = []
        for index in range(len(plan.clips)):
            filters.append(f"[{index}:v]format=yuv420p,setsar=1[v{index}]")
            filters.append(
                f"[{index}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"asetpts=PTS-STARTPTS[a{index}]"
            )

        duration = plan.transition_s
        v_prev, a_prev = "v0", "a0"
        for index in range(1, len(plan.clips)):
            offset = sum(clip.duration_s for clip in plan.clips[:index]) - duration * index
            offset = max(0.0, offset)
            v_out, a_out = f"vx{index}", f"ax{index}"
            filters.append(
                f"[{v_prev}][{index}:v]xfade=transition=fade:"
                f"duration={duration:.3f}:offset={offset:.3f}[{v_out}]"
            )
            filters.append(
                f"[{a_prev}][{index}:a]acrossfade=d={duration:.3f}:c1=tri:c2=tri[{a_out}]"
            )
            v_prev, a_prev = v_out, a_out
        filters.append(f"[{v_prev}]null[vout]")
        filters.append(f"[{a_prev}]anull[aout]")
        return ";".join(filters)

    @staticmethod
    def _compilation_metadata_txt(meta: dict) -> str:
        order = " → ".join(meta.get("order") or [])
        chapters = "\n".join(
            f"  {chapter['time_s']:.1f}s - {chapter['title']}"
            for chapter in (meta.get("chapters") or [])
        )
        return (
            f"{FFmpegRenderer._metadata_txt(meta)}\n"
            f"Ordem: {order}\n"
            f"Transição: {meta.get('transition')} ({meta.get('transition_s')}s)\n"
            f"Capítulos:\n{chapters}\n"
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
        crop_x_override: float | None = None,
        crop_vertical_bias: float = 0.0,
        zoom_pulses: list[ZoomPulse] | None = None,
        normalize_audio: bool = False,
        target_lufs: float = -14.0,
        true_peak: float = -1.0,
        lra: float = 11.0,
        provenance_digest: str | None = None,
        commentary_path: Path | None = None,
        commentary_delay_s: float = 0.0,
        commentary_volume: float = 1.0,
        editorial_headline: str | None = None,
        source_credit: str | None = None,
        visual_editorial_enabled: bool = True,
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
        commentary = commentary_path is not None
        if commentary:
            base.extend(["-i", str(commentary_path)])

        filter_complex = self._build_filter_complex(
            segments=segments,
            output_format=output_format,
            ass_path=ass_path,
            crop_keyframes=crop_keyframes,
            crop_x_override=crop_x_override,
            crop_vertical_bias=crop_vertical_bias,
            zoom_pulses=zoom_pulses,
            normalize_audio=normalize_audio and not commentary,
            target_lufs=target_lufs,
            true_peak=true_peak,
            lra=lra,
            editorial_headline=editorial_headline,
            source_credit=source_credit,
            visual_editorial_enabled=visual_editorial_enabled,
        )
        out_audio = "[aout]"
        if commentary:
            filter_complex += self._commentary_mix_filter(
                audio_input_index=1,
                delay_s=commentary_delay_s,
                volume=commentary_volume,
                normalize_audio=normalize_audio,
                target_lufs=target_lufs,
                true_peak=true_peak,
                lra=lra,
            )
            out_audio = "[aout_final]"
        watermark = (
            ["-metadata", f"comment=OpenCut provenance {provenance_digest}"]
            if provenance_digest
            else []
        )

        return base + [
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            out_audio,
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
            *watermark,
            str(video_path),
        ]

    @staticmethod
    def _commentary_mix_filter(
        *,
        audio_input_index: int,
        delay_s: float = 0.0,
        volume: float = 1.0,
        normalize_audio: bool = False,
        target_lufs: float = -14.0,
        true_peak: float = -1.0,
        lra: float = 11.0,
    ) -> str:
        """Mixa `commentary.wav` (voz humana/externa) com a trilha original.

        Aplica `adelay`, `volume`, `amix`, e reaplica `loudnorm` + scrub NaN (Fase 4)
        DEPOIS do mix. `[aout]` é a trilha original; saída `[aout_final]`.
        """
        delay_ms = max(0, int(round(delay_s * 1000)))
        vol = max(0.0, float(volume))
        commentary_chain = (
            f"[{audio_input_index}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"asetpts=PTS-STARTPTS,adelay={delay_ms}|{delay_ms},volume={vol:.3f}[c]"
        )
        mix = (
            "[aout]aformat=sample_rates=48000:channel_layouts=stereo[aorig];"
            "[aorig][c]amix=inputs=2:duration=first:normalize=0[amixed]"
        )
        scrub = "afftfilt=real='if(isnan(re),0,re)':imag='if(isnan(im),0,im)',aresample=async=1"
        if normalize_audio:
            # Issue #2: asetpts recalcula timestamps (nº de amostras) antes do
            # aresample async; sem isso o async insere ~2,26s de silêncio no início.
            final = (
                f"[amixed]loudnorm=I={target_lufs:.1f}:TP={true_peak:.1f}:LRA={lra:.1f},"
                f"asetpts=N/SR/TB,{scrub}[aout_final]"
            )
        else:
            final = "[amixed]anull[aout_final]"
        return ";" + ";".join([commentary_chain, mix, final])

    def _build_filter_complex(
        self,
        *,
        segments: list[KeptSegment],
        output_format: OutputFormat,
        ass_path: Path,
        crop_keyframes: list[CropKeyframe] | None,
        crop_x_override: float | None = None,
        crop_vertical_bias: float = 0.0,
        zoom_pulses: list[ZoomPulse] | None = None,
        normalize_audio: bool = False,
        target_lufs: float = -14.0,
        true_peak: float = -1.0,
        lra: float = 11.0,
        editorial_headline: str | None = None,
        source_credit: str | None = None,
        visual_editorial_enabled: bool = True,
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
                output_format=output_format,
                crop_keyframes=crop_keyframes,
                crop_x_override=crop_x_override,
                crop_vertical_bias=crop_vertical_bias,
            )
            video_filters.append(
                f"[0:v]trim=start={s:.3f}:end={e:.3f},{vf},setpts=PTS-STARTPTS[{vlabel}]"
            )
            audio_filters.append(
                f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[{alabel}]"
            )
            concat_inputs.append(f"[{vlabel}][{alabel}]")

        n = len(segments)
        audio_label = "acat" if normalize_audio else "aout"
        concat = "".join(concat_inputs) + f"concat=n={n}:v=1:a=1[vcat][{audio_label}]"
        sub_filter = f"subtitles='{self._escape_filter_path(ass_path)}'"
        total_duration = max(0.0, sum(max(0.0, s.dst_end - s.dst_start) for s in segments))
        visual = self._editorial_visual_filter(
            output_format=output_format,
            editorial_headline=editorial_headline,
            source_credit=source_credit,
            total_duration=total_duration,
            enabled=visual_editorial_enabled,
        )
        zoom = self._zoom_filter(output_format, zoom_pulses)
        zoom_prefix = f"{zoom}," if zoom else ""
        final_v = f"[vcat]{zoom_prefix}{sub_filter}{visual}[vout]"
        # Issue #2: loudnorm após o concat deixa timestamps inconsistentes e o
        # aresample=async=1 insere um buraco de silêncio de ~2,26s no início.
        # asetpts=N/SR/TB recalcula os timestamps pelo nº de amostras antes dele.
        audio_final = (
            f"[{audio_label}]loudnorm=I={target_lufs:.1f}:TP={true_peak:.1f}:LRA={lra:.1f},"
            "asetpts=N/SR/TB,"
            "afftfilt=real='if(isnan(re),0,re)':imag='if(isnan(im),0,im)',"
            "aresample=async=1[aout]"
            if normalize_audio
            else ""
        )
        tail = [concat, final_v] + ([audio_final] if audio_final else [])
        return ";".join(video_filters + audio_filters + tail)

    def _segment_video_filter(
        self,
        *,
        output_format: OutputFormat,
        crop_keyframes: list[CropKeyframe] | None,
        crop_x_override: float | None = None,
        crop_vertical_bias: float = 0.0,
    ) -> str:
        if output_format == OutputFormat.VERTICAL_9_16:
            crop = self._vertical_crop_filter(
                crop_keyframes,
                crop_x_override=crop_x_override,
                crop_vertical_bias=crop_vertical_bias,
            )
            return f"{crop},scale=1080:1920:flags=lanczos"
        return (
            "scale=1920:1080:force_original_aspect_ratio=decrease,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black"
        )

    @staticmethod
    def _escape_filter_expr(expr: str) -> str:
        # ffmpeg filtergraph: commas separate filters/args; escape commas inside expressions
        return expr.replace(",", "\\,")

    def _vertical_crop_filter(
        self,
        crop_keyframes: list[CropKeyframe] | None,
        *,
        crop_x_override: float | None = None,
        crop_vertical_bias: float = 0.0,
    ) -> str:
        # crop to 9:16 based on input height (landscape source expected)
        crop_w = self._escape_filter_expr("min(iw,ih*9/16)")
        crop_h = self._escape_filter_expr("min(ih,iw*16/9)")
        if crop_x_override is not None:
            cx = min(1.0, max(0.0, float(crop_x_override)))
            x_expr = self._escape_filter_expr(f"clip({cx:.6f}*iw-ow/2,0,iw-ow)")
        elif not crop_keyframes:
            x_expr = "(iw-ow)/2"
        else:
            x_expr = self._escape_filter_expr(self._build_crop_x_expression(crop_keyframes))
        y_expr = self._escape_filter_expr(
            self._build_crop_y_expression(crop_keyframes, vertical_bias=crop_vertical_bias)
        )
        return f"crop={crop_w}:{crop_h}:{x_expr}:{y_expr}"

    @staticmethod
    def _limit_crop_keyframes(
        keyframes: list[CropKeyframe], max_keyframes: int = 16
    ) -> list[CropKeyframe]:
        """Limita a `max_keyframes` para não exceder o nesting do parser `eval`."""
        kfs = sorted(keyframes, key=lambda k: k.t)
        if len(kfs) > max_keyframes:
            stride = (len(kfs) - 1) / float(max_keyframes - 1)
            kfs = [kfs[min(len(kfs) - 1, round(i * stride))] for i in range(max_keyframes)]
        # dedupe by t
        dedup: list[CropKeyframe] = []
        for k in kfs:
            if not dedup or abs(k.t - dedup[-1].t) > 1e-3:
                dedup.append(k)
            else:
                dedup[-1] = k
        return dedup

    @staticmethod
    def _build_crop_x_expression(keyframes: list[CropKeyframe]) -> str:
        """Build ffmpeg expression for crop x (clip-relative t) from normalized cx keyframes.

        Limita a `max_keyframes` para não exceder profundidade de nesting do parser
        `eval` do FFmpeg (Missing ')'/too many args em clips longos).
        """
        if not keyframes:
            return "(iw-ow)/2"
        kfs = FFmpegRenderer._limit_crop_keyframes(keyframes)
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
    def _build_crop_y_expression(
        keyframes: list[CropKeyframe] | None, *, vertical_bias: float = 0.0
    ) -> str:
        """Posiciona o crop vertical usando `cy` e uma margem de segurança no topo.

        `vertical_bias` > 0 sobe a janela (mais espaço acima da cabeça); é a
        fração da altura do crop deslocada. O `clip` mantém a janela no quadro.
        """
        bias = max(-0.5, min(0.5, float(vertical_bias)))
        anchor = 0.5 + bias
        if not keyframes:
            return f"clip((ih-oh)/2-{bias:.6f}*oh,0,ih-oh)"
        kfs = FFmpegRenderer._limit_crop_keyframes(keyframes)
        if len(kfs) == 1:
            cy = min(1.0, max(0.0, kfs[0].cy))
            return f"clip({cy:.6f}*ih-{anchor:.6f}*oh,0,ih-oh)"

        def interp_expr(a: CropKeyframe, b: CropKeyframe) -> str:
            c0 = min(1.0, max(0.0, a.cy))
            c1 = min(1.0, max(0.0, b.cy))
            dt = max(1e-3, b.t - a.t)
            if abs(c1 - c0) < 1e-6:
                return f"{c0:.6f}"
            return f"({c0:.6f}+{(c1 - c0):.6f}*(t-{a.t:.3f})/{dt:.3f})"

        expr = interp_expr(kfs[-2], kfs[-1])
        expr = f"clip({expr}*ih-{anchor:.6f}*oh,0,ih-oh)"
        for i in range(len(kfs) - 2, -1, -1):
            a, b = kfs[i], kfs[i + 1]
            seg = interp_expr(a, b)
            expr = f"if(lt(t,{b.t:.3f}),clip({seg}*ih-{anchor:.6f}*oh,0,ih-oh),{expr})"
        c0 = min(1.0, max(0.0, kfs[0].cy))
        expr = f"if(lt(t,{kfs[0].t:.3f}),clip({c0:.6f}*ih-{anchor:.6f}*oh,0,ih-oh),{expr})"
        return expr

    @staticmethod
    def _build_zoom_expression(pulses: list[ZoomPulse], max_pulses: int = 6) -> str:
        """Soma de pulsos suaves (seno ao quadrado) como fator de zoom >= 1."""
        valid = [
            pulse for pulse in pulses if pulse.end > pulse.start + 0.05 and pulse.strength > 1e-4
        ]
        valid.sort(key=lambda pulse: pulse.start)
        terms: list[str] = []
        for pulse in valid[:max_pulses]:
            duration = pulse.end - pulse.start
            strength = min(0.25, float(pulse.strength))
            terms.append(
                f"{strength:.4f}*pow(sin(PI*(t-{pulse.start:.3f})/{duration:.3f}),2)"
                f"*between(t,{pulse.start:.3f},{pulse.end:.3f})"
            )
        return "1" if not terms else "1+" + "+".join(terms)

    def _zoom_filter(self, output_format: OutputFormat, pulses: list[ZoomPulse] | None) -> str:
        if not pulses:
            return ""
        expr = self._escape_filter_expr(self._build_zoom_expression(pulses))
        if expr == "1":
            return ""
        vertical = output_format == OutputFormat.VERTICAL_9_16
        target = "1080:1920" if vertical else "1920:1080"
        # `scale` aceita eval=frame com `t`; o crop fixo recentraliza o punch-in.
        return (
            f"scale=w=trunc(iw*({expr})/2)*2:h=trunc(ih*({expr})/2)*2:eval=frame,"
            f"crop={target}:x=(iw-ow)/2:y=(ih-oh)/2"
        )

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
        return resolve_ffmpeg()

    @staticmethod
    def _resolve_fontfile() -> str | None:
        """Localiza uma fonte TTF/TTC para `drawtext` (Windows/mac/Linux). None se indisponível."""
        candidates = [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/calibri.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/Library/Fonts/Arial.ttf",
        ]
        for c in candidates:
            if Path(c).exists():
                return c
        return None

    @staticmethod
    def _escape_drawtext(text: str) -> str:
        """Escapa texto p/ `drawtext` (dentro de aspas simples)."""
        s = (text or "").strip()
        s = s.replace("\\", "\\\\").replace("'", "").replace(":", "\\:").replace("%", "\\%")
        s = s.replace("[", "\\[").replace("]", "\\]").replace(",", "\\,").replace("\n", " ")
        return s

    def _editorial_visual_filter(
        self,
        *,
        output_format: OutputFormat,
        editorial_headline: str | None,
        source_credit: str | None,
        total_duration: float,
        enabled: bool,
    ) -> str:
        """Camada editorial visual (Fase 2.5/YPP).

        Headline contextual + crédito + card de fechamento. Cadeia aplicada APÓS `subtitles`.
        """
        if not enabled:
            return ""
        fontfile = self._resolve_fontfile()
        if fontfile is None:
            # Sem fonte + fontconfig disponível: não quebra o render, apenas não desenha texto.
            return ""
        font_opt = f"fontfile='{self._escape_filter_path(Path(fontfile))}':"
        vertical = output_format == OutputFormat.VERTICAL_9_16
        fontsize = 48 if vertical else 42
        filters: list[str] = []
        # Barra no topo + headline contextual
        headline = self._escape_drawtext(editorial_headline or "")
        if headline:
            filters.append(
                "drawbox=x=0:y=0:w=iw:h=150:color=black@0.55:t=fill"
                if vertical
                else "drawbox=x=0:y=0:w=iw:h=110:color=black@0.55:t=fill"
            )
            filters.append(
                f"drawtext={font_opt}text='{headline}':fontcolor=white:fontsize={fontsize}:"
                f"x=(w-text_w)/2:y={'55' if vertical else '35'}:box=0"
            )
        # Crédito/contexto da fonte
        credit = self._escape_drawtext(source_credit or "")
        if credit:
            filters.append(
                f"drawtext={font_opt}text='{credit}':fontcolor=white@0.85:fontsize={fontsize - 14}:"
                f"x=w-text_w-40:y=h-text_h-{'120' if vertical else '60'}:"
                "box=1:boxcolor=black@0.5:boxborderw=8"
            )
        # Card/texto de fechamento nos últimos 1.5s
        end_label = self._escape_drawtext(editorial_headline or "")
        if end_label and total_duration > 1.5:
            start = max(0.0, total_duration - 1.5)
            filters.append(
                f"drawbox=x=0:y=ih*0.42:w=iw:h=ih*0.16:color=black@0.7:t=fill:"
                f"enable='gte(t,{start:.3f})'"
            )
            filters.append(
                f"drawtext={font_opt}text='{end_label}':fontcolor=white:fontsize={fontsize + 6}:"
                f"x=(w-text_w)/2:y=(h-text_h)/2:enable='gte(t,{start:.3f})'"
            )
        return "".join("," + f for f in filters)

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
