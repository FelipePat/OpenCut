import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.adapters.media.ffmpeg_renderer import (
    CropKeyframe as RenderCropKeyframe,
)
from core.adapters.media.ffmpeg_renderer import (
    FFmpegRenderer,
    ZoomPulse,
)
from core.adapters.media.ffmpeg_renderer import (
    KeptSegment as RenderKeptSegment,
)
from core.adapters.media.silence_detector import (
    KeptSegment,
    SilenceDetector,
    build_kept_segments,
)
from core.adapters.subtitles.ass_karaoke_builder import AssKaraokeBuilder
from core.adapters.vision.face_tracker import CropKeyframe, FaceTracker
from core.domain.candidate import ClipCandidate
from core.domain.compilation import (
    CompilationTransition,
    RenderKind,
)
from core.domain.compliance import ComplianceStatus
from core.domain.enums import (
    CandidateStatus,
    OutputFormat,
    ProjectStatus,
    RenderStatus,
)
from core.domain.project import Project
from core.domain.render import RenderResult
from core.pipeline.cache import (
    mark_step_completed,
    mark_step_failed,
    mark_step_running,
    should_skip_step,
)
from core.services.compilation_render_service import CompilationRenderService
from core.services.compliance_service import ComplianceService
from core.services.provenance_service import ProvenanceService
from core.services.rights_service import RightsService
from core.services.workspace_service import WorkspaceService
from core.utils.emphasis import emphasis_windows
from core.utils.hashing import file_signature, sha256_json
from core.utils.paths import ensure_dir
from core.utils.time_remap import remap_interval
from core.utils.timecode import format_srt

logger = logging.getLogger(__name__)


@dataclass
class EditPlan:
    """Detected edits for one candidate, plus the artifacts that describe them."""

    kept_segments: list[KeptSegment] | None = None
    crop_keyframes: list[CropKeyframe] | None = None
    warnings: list[str] = field(default_factory=list)
    artifacts: dict[str, str] = field(default_factory=dict)


class RenderService:
    def __init__(self, workspace_service: WorkspaceService) -> None:
        self.ws = workspace_service

    def render(
        self,
        project: Project,
        candidate_id: str | None = None,
        output_format: OutputFormat | str | None = None,
        force: bool = False,
        candidate_ids: list[str] | None = None,
        compile: bool | None = None,
        transition: CompilationTransition | str | None = None,
        transition_s: float | None = None,
        order: list[str] | None = None,
    ) -> Project:
        fmt = self._resolve_format(output_format, project)
        candidates = self._select_candidates(project, candidate_id, candidate_ids)
        if not candidates:
            raise RuntimeError("Nenhum candidato aprovado. Execute review e aprove candidatos.")

        if not project.source.local_video_path:
            raise RuntimeError("Projeto não possui mídia local ingerida.")
        source_video = Path(project.source.local_video_path)
        if not source_video.exists():
            raise RuntimeError(f"Mídia fonte não encontrada: {source_video}")
        if not project.transcript:
            raise RuntimeError(
                "Projeto não possui transcrição. Execute transcribe antes de renderizar."
            )

        prelim_warnings: list[str] = []
        try:
            rights_report = RightsService(self.ws).analyze(project, force=force)
            prelim_warnings.append(f"rights: {RightsService.summary(rights_report)}")
        except Exception as exc:
            prelim_warnings.append(f"rights: falha não fatal: {exc}")

        cache_key = self._cache_key(project, candidates, fmt)
        step_name = self._step_name(fmt, candidate_id)
        compile_requested = self._should_compile(
            project, candidates, candidate_id, candidate_ids, compile, fmt, order
        )

        if (
            should_skip_step(project, step_name, cache_key, force)
            and self._renders_exist(project, candidates, fmt)
            and (not compile_requested or self._compilation_exists(project, fmt))
        ):
            logger.info("Render step cache hit for %s (%s)", project.project_id, step_name)
            project.status = ProjectStatus.RENDERED
            self.ws.save_project(project)
            return project

        mark_step_running(project, step_name, cache_key, self.ws)
        if project.status == ProjectStatus.FAILED:
            project.status = ProjectStatus.REVIEWED
            self.ws.save_project(project)

        all_artifacts: dict[str, str] = {}
        warnings: list[str] = list(prelim_warnings)
        provenance = ProvenanceService()
        normalize_audio = bool(project.settings.audio_normalize_enabled)
        plans_by_id: dict[str, EditPlan] = {}
        video_paths: dict[str, Path] = {}

        try:
            out_dir = self._output_dir(project, fmt)
            ensure_dir(out_dir)

            for candidate in candidates:
                render_result = self._upsert_render_result(project, candidate.id, fmt)
                render_result.status = RenderStatus.RUNNING
                render_result.error = None
                self.ws.save_project(project)

                try:
                    plan = self._prepare_edit_plan(project, source_video, candidate, fmt, force)
                    plans_by_id[candidate.id] = plan
                    all_artifacts.update(plan.artifacts)
                    warnings.extend(f"{candidate.id}: {warning}" for warning in plan.warnings)

                    ass_path = out_dir / f"{candidate.id}.ass"
                    srt_path = out_dir / f"{candidate.id}.srt"

                    self._write_clip_srt(
                        project, candidate.start, candidate.end, srt_path, plan.kept_segments
                    )
                    AssKaraokeBuilder().build_for_clip(
                        transcript=project.transcript,
                        clip_start=candidate.start,
                        clip_end=candidate.end,
                        output_path=ass_path,
                        output_format=fmt,
                        words_per_line=project.settings.subtitle_words_per_line,
                        style_name=project.settings.subtitle_style,
                        kept_segments=plan.kept_segments,
                        subtitle_overrides=candidate.subtitle_overrides,
                    )

                    clip_digest = provenance.digest(
                        {
                            "kind": "clip",
                            "project_id": project.project_id,
                            "candidate_id": candidate.id,
                            "origin": project.source.origin,
                            "start": candidate.start,
                            "end": candidate.end,
                            "audio_normalized": normalize_audio,
                        }
                    )
                    outputs = FFmpegRenderer().render_clip(
                        source_video=source_video,
                        clip_start=candidate.start,
                        clip_end=candidate.end,
                        ass_path=ass_path,
                        srt_path=srt_path,
                        output_dir=out_dir,
                        output_format=fmt,
                        candidate_id=candidate.id,
                        title=candidate.title,
                        description=candidate.description,
                        editorial_headline=(
                            candidate.editorial_headline or candidate.title or ""
                        ).strip(),
                        source_credit=(
                            project.source.channel or project.source.origin or ""
                        ).strip(),
                        visual_editorial_enabled=bool(
                            getattr(project.settings, "visual_editorial_enabled", True)
                        ),
                        hashtags=candidate.hashtags,
                        kept_segments=self._to_render_segments(plan.kept_segments),
                        crop_keyframes=self._to_render_keyframes(plan.crop_keyframes),
                        crop_x_override=candidate.crop_x,
                        crop_vertical_bias=candidate.crop_vertical_bias,
                        zoom_pulses=self._zoom_pulses(project, candidate, plan),
                        auto_crop_enabled=bool(
                            project.settings.auto_crop_enabled
                            and project.settings.crop_mode == "single_speaker"
                        ),
                        normalize_audio=normalize_audio,
                        target_lufs=project.settings.audio_target_lufs,
                        true_peak=project.settings.audio_true_peak,
                        lra=project.settings.audio_lra,
                        provenance_digest=clip_digest,
                        commentary_path=self._commentary_path(project, candidate.id),
                    )

                    video_paths[candidate.id] = outputs.video_path
                    render_result.status = RenderStatus.DONE
                    render_result.video_path = str(outputs.video_path)
                    render_result.ass_path = str(outputs.ass_path)
                    render_result.srt_path = str(outputs.srt_path)
                    render_result.metadata_json_path = str(outputs.metadata_json_path)
                    render_result.metadata_txt_path = str(outputs.metadata_txt_path)
                    render_result.thumbnail_path = (
                        str(outputs.thumbnail_path) if outputs.thumbnail_path else None
                    )
                    render_result.ffmpeg_log_path = str(outputs.ffmpeg_log_path)
                    render_result.jump_cut_applied = outputs.jump_cut_applied
                    render_result.auto_crop_applied = outputs.auto_crop_applied
                    render_result.audio_normalized = outputs.audio_normalized
                    render_result.commentary_applied = outputs.commentary_applied
                    render_result.commentary_path = (
                        str(self._commentary_path(project, candidate.id))
                        if outputs.commentary_applied
                        else None
                    )
                    render_result.synthetic_audio = False
                    render_result.provenance_digest = clip_digest
                    record = provenance.build_clip(
                        project=project,
                        candidate_id=candidate.id,
                        video_path=outputs.video_path,
                        ass_path=outputs.ass_path,
                        srt_path=outputs.srt_path,
                        audio_normalized=outputs.audio_normalized,
                        jump_cut_applied=outputs.jump_cut_applied,
                        auto_crop_applied=outputs.auto_crop_applied,
                    )
                    manifest_path = out_dir / f"{candidate.id}.provenance.json"
                    provenance.save(record, manifest_path)
                    all_artifacts[f"{candidate.id}:provenance"] = str(manifest_path)
                    candidate.status = CandidateStatus.RENDERED
                    self.ws.save_project(project)
                except Exception as exc:
                    render_result.status = RenderStatus.FAILED
                    render_result.error = str(exc)
                    self.ws.save_project(project)
                    raise

            if project.settings.compliance_enabled and video_paths:
                self._enforce_compliance(project, warnings, all_artifacts)

            if compile_requested:
                self._render_compilation(
                    project=project,
                    candidates=candidates,
                    plans_by_id=plans_by_id,
                    video_paths=video_paths,
                    fmt=fmt,
                    transition=transition,
                    transition_s=transition_s,
                    order=order,
                    force=force,
                    cache_key=cache_key,
                    artifacts=all_artifacts,
                    warnings=warnings,
                )

            render_artifacts = {
                f"{c.id}:{getattr(fmt, 'value', fmt)}": self._render_artifact_path(
                    project, c.id, fmt
                )
                for c in candidates
            }
            message = (
                f"Render concluído: {len(candidates)} candidato(s) em {getattr(fmt, 'value', fmt)}"
            )
            if warnings:
                message += ". Avisos: " + "; ".join(warnings)
            mark_step_completed(
                project,
                step_name,
                self.ws,
                artifacts={**all_artifacts, **render_artifacts},
                message=message,
            )
            project.status = ProjectStatus.RENDERED
            self.ws.save_project(project)
            return project
        except Exception as exc:
            logger.exception("Render failed for project %s", project.project_id)
            mark_step_failed(project, step_name, self.ws, str(exc))
            raise

    def _enforce_compliance(
        self, project: Project, warnings: list[str], artifacts: dict[str, str]
    ) -> None:
        try:
            report = ComplianceService(self.ws).evaluate(project, force=True)
        except Exception as exc:
            warnings.append(f"compliance: falha não fatal: {exc}")
            return

        if project.artifacts.compliance_json:
            artifacts["compliance"] = project.artifacts.compliance_json

        status = str(getattr(report.status, "value", report.status))
        if status == ComplianceStatus.NEEDS_REVIEW.value:
            warnings.append("compliance: revisar antes de publicar (needs_review)")
            return
        if status != ComplianceStatus.BLOCKED.value:
            return

        blocked = [
            target
            for target in report.targets
            if str(getattr(target.status, "value", target.status)) == ComplianceStatus.BLOCKED.value
        ]
        blocked_paths = {target.path for target in blocked}
        details = "; ".join(
            f"{target.target}: "
            + ", ".join(
                check.detail
                for check in target.checks
                if str(getattr(check.status, "value", check.status))
                == ComplianceStatus.BLOCKED.value
            )
            for target in blocked
        )
        message = f"Compliance bloqueou o render: {details or 'falha técnica'}"
        for render in project.renders:
            if render.video_path and render.video_path in blocked_paths:
                render.status = RenderStatus.FAILED
                render.error = message
        self.ws.save_project(project)
        if project.settings.compliance_strict:
            raise RuntimeError(message)
        warnings.append(message)

    def _render_compilation(
        self,
        project: Project,
        candidates: list[ClipCandidate],
        plans_by_id: dict[str, EditPlan],
        video_paths: dict[str, Path],
        fmt: OutputFormat,
        transition: CompilationTransition | str | None,
        transition_s: float | None,
        order: list[str] | None,
        force: bool,
        cache_key: str,
        artifacts: dict[str, str],
        warnings: list[str],
    ) -> None:
        outcome = CompilationRenderService(self.ws).render(
            project=project,
            candidates=candidates,
            plans_by_id=plans_by_id,
            video_paths=video_paths,
            fmt=fmt,
            transition=transition,
            transition_s=transition_s,
            order=order,
            force=force,
            render_cache_key=cache_key,
            artifacts=artifacts,
        )
        artifacts.update(outcome.artifacts)
        if outcome.warning:
            warnings.append(outcome.warning)

    @staticmethod
    def _format_folder(fmt: OutputFormat) -> str:
        return "9x16" if fmt == OutputFormat.VERTICAL_9_16 else "16x9"

    @staticmethod
    def _should_compile(
        project: Project,
        candidates: list[ClipCandidate],
        candidate_id: str | None,
        candidate_ids: list[str] | None,
        compile: bool | None,
        fmt: OutputFormat | None = None,
        order: list[str] | None = None,
    ) -> bool:
        if compile is not None:
            return bool(compile)
        if candidate_id or candidate_ids is not None:
            return False
        if order:
            return True
        if not project.settings.compilation_enabled:
            return False
        if fmt is not None and fmt != OutputFormat.HORIZONTAL_16_9:
            return False
        return len(candidates) >= 2

    @staticmethod
    def _compilation_exists(project: Project, fmt: OutputFormat) -> bool:
        result = next(
            (
                r
                for r in project.renders
                if r.candidate_id == "compilation"
                and r.format == fmt
                and r.render_kind == RenderKind.COMPILATION
                and r.status == RenderStatus.DONE
            ),
            None,
        )
        return bool(result and result.video_path and Path(result.video_path).exists())

    def _prepare_edit_plan(
        self,
        project: Project,
        source_video: Path,
        candidate: ClipCandidate,
        fmt: OutputFormat,
        force: bool,
    ) -> EditPlan:
        step_name = f"edit:{candidate.id}"
        cache_key = self._edit_cache_key(project, source_video, candidate, fmt)

        if should_skip_step(project, step_name, cache_key, force):
            cached = project.steps.get(step_name)
            if cached:
                plan = self._load_edit_plan(cached.artifacts)
                logger.info("Edit step cache hit for %s (%s)", project.project_id, step_name)
                return plan

        mark_step_running(project, step_name, cache_key, self.ws)
        plan = self._detect_edits(project, source_video, candidate, fmt)
        message = "Edição automática concluída"
        if plan.warnings:
            message += ". Avisos: " + "; ".join(plan.warnings)
        mark_step_completed(project, step_name, self.ws, artifacts=plan.artifacts, message=message)
        return plan

    @staticmethod
    def _load_edit_plan(artifacts: dict[str, str]) -> EditPlan:
        plan = EditPlan(artifacts=dict(artifacts))
        silences_path = artifacts.get("silences")
        if silences_path and Path(silences_path).exists():
            data = json.loads(Path(silences_path).read_text(encoding="utf-8"))
            segments = data.get("kept_segments") or []
            plan.kept_segments = [KeptSegment(**item) for item in segments] or None
        crop_path = artifacts.get("crop")
        if crop_path and Path(crop_path).exists():
            plan.crop_keyframes = FaceTracker.load_crop_path(crop_path) or None
        return plan

    def _detect_edits(
        self,
        project: Project,
        source_video: Path,
        candidate: ClipCandidate,
        fmt: OutputFormat,
    ) -> EditPlan:
        settings = project.settings
        clip_duration = max(0.1, candidate.end - candidate.start)
        plan = EditPlan()
        analysis_dir = Path(project.workspace_dir) / "analysis"
        ensure_dir(analysis_dir)

        if settings.jump_cut_enabled:
            try:
                silences = SilenceDetector().detect(
                    str(source_video),
                    candidate.start,
                    candidate.end,
                    min_silence_s=float(settings.jump_cut_silence_s),
                )
                kept = build_kept_segments(
                    clip_duration,
                    silences,
                    padding_s=float(settings.jump_cut_padding_s),
                )
                no_effective_cut = (
                    len(kept) == 1
                    and abs(kept[0].src_start) < 0.01
                    and abs(kept[0].src_end - clip_duration) < 0.01
                )
                if not no_effective_cut:
                    plan.kept_segments = kept

                path = analysis_dir / f"{candidate.id}.silences.json"
                payload = {
                    "candidate_id": candidate.id,
                    "clip_start": candidate.start,
                    "clip_end": candidate.end,
                    "silences": [
                        {"start": s.start, "end": s.end, "duration": s.duration} for s in silences
                    ],
                    "kept_segments": [
                        {
                            "src_start": seg.src_start,
                            "src_end": seg.src_end,
                            "dst_start": seg.dst_start,
                            "dst_end": seg.dst_end,
                        }
                        for seg in kept
                    ],
                }
                path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                project.artifacts.silences_json = str(path)
                plan.artifacts["silences"] = str(path)
            except Exception as exc:
                logger.warning("Jump cut detection failed: %s", exc)
                plan.warnings.append(f"jump cut desativado: {exc}")

        use_auto_crop = (
            settings.auto_crop_enabled
            and settings.crop_mode == "single_speaker"
            and fmt == OutputFormat.VERTICAL_9_16
        )
        if use_auto_crop:
            try:
                tracker = FaceTracker()
                keyframes = tracker.detect_crop_path(
                    str(source_video),
                    candidate.start,
                    candidate.end,
                    sample_fps=float(settings.crop_sample_fps),
                    smooth_window=int(settings.crop_smooth_window),
                )
                if keyframes:
                    path = analysis_dir / f"{candidate.id}.crop_path.json"
                    tracker.save_crop_path(keyframes, path)
                    project.artifacts.crop_path_json = str(path)
                    plan.crop_keyframes = keyframes
                    plan.artifacts["crop"] = str(path)
                else:
                    plan.warnings.append("nenhum rosto detectado; usando center crop")
            except Exception as exc:
                logger.warning("Face tracking failed: %s", exc)
                plan.warnings.append(f"auto-crop desativado: {exc}")

        self.ws.save_project(project)
        return plan

    @staticmethod
    def _edit_cache_key(
        project: Project,
        source_video: Path,
        candidate: ClipCandidate,
        fmt: OutputFormat,
    ) -> str:
        settings = project.settings
        payload = {
            "step": "edit",
            "candidate": candidate.id,
            "start": candidate.start,
            "end": candidate.end,
            "format": str(getattr(fmt, "value", fmt)),
            "jump_cut_enabled": settings.jump_cut_enabled,
            "jump_cut_silence_s": settings.jump_cut_silence_s,
            "jump_cut_padding_s": settings.jump_cut_padding_s,
            "auto_crop_enabled": settings.auto_crop_enabled,
            "crop_mode": settings.crop_mode,
            "crop_sample_fps": settings.crop_sample_fps,
            "crop_smooth_window": settings.crop_smooth_window,
            "noise_db": -30.0,
        }
        if source_video.exists():
            payload["source"] = file_signature(source_video)
        return sha256_json(payload)

    @staticmethod
    def _zoom_pulses(
        project: Project, candidate: ClipCandidate, plan: EditPlan
    ) -> list[ZoomPulse] | None:
        settings = project.settings
        if (
            not settings.zoom_enabled
            or settings.zoom_strength <= 0
            or settings.zoom_max_pulses <= 0
        ):
            return None
        transcript = project.transcript
        if transcript is None:
            return None
        words: list[Any] = list(transcript.words)
        if not words:
            words = [word for segment in transcript.segments for word in segment.words]
        if not words:
            words = list(transcript.segments)
        if not words:
            return None
        windows = emphasis_windows(
            words,
            clip_start=candidate.start,
            clip_end=candidate.end,
            kept_segments=plan.kept_segments,
            max_pulses=int(settings.zoom_max_pulses),
        )
        if not windows:
            return None
        strength = float(settings.zoom_strength)
        return [
            ZoomPulse(
                start=window.start,
                end=window.end,
                strength=strength * (0.55 + 0.45 * window.score),
            )
            for window in windows
        ]

    @staticmethod
    def _to_render_segments(segments: list[KeptSegment] | None) -> list[RenderKeptSegment] | None:
        if not segments:
            return None
        return [
            RenderKeptSegment(
                src_start=seg.src_start,
                src_end=seg.src_end,
                dst_start=seg.dst_start,
                dst_end=seg.dst_end,
            )
            for seg in segments
        ]

    @staticmethod
    def _to_render_keyframes(
        keyframes: list[CropKeyframe] | None,
    ) -> list[RenderCropKeyframe] | None:
        if not keyframes:
            return None
        return [
            RenderCropKeyframe(t=keyframe.t, cx=keyframe.cx, cy=keyframe.cy)
            for keyframe in keyframes
        ]

    @staticmethod
    def _resolve_format(output_format: OutputFormat | str | None, project: Project) -> OutputFormat:
        if output_format is None:
            fmt = project.settings.default_format
            return fmt if isinstance(fmt, OutputFormat) else OutputFormat(str(fmt))
        if isinstance(output_format, OutputFormat):
            return output_format
        return OutputFormat(str(output_format))

    @staticmethod
    def _select_candidates(
        project: Project,
        candidate_id: str | None,
        candidate_ids: list[str] | None = None,
    ) -> list[ClipCandidate]:
        approved = [
            c
            for c in project.candidates
            if c.status in {CandidateStatus.APPROVED, CandidateStatus.RENDERED}
        ]
        if candidate_ids is not None:
            by_id = {c.id: c for c in project.candidates}
            selected: list[ClipCandidate] = []
            for cid in candidate_ids:
                candidate = by_id.get(cid)
                if candidate is None:
                    raise ValueError(f"Candidato não encontrado: {cid}")
                if candidate.status not in {CandidateStatus.APPROVED, CandidateStatus.RENDERED}:
                    raise ValueError(f"Candidato {cid} não está aprovado para renderização.")
                selected.append(candidate)
            return selected
        if candidate_id:
            chosen = [c for c in project.candidates if c.id == candidate_id]
            if not chosen:
                raise ValueError(f"Candidato não encontrado: {candidate_id}")
            if chosen[0].status not in {CandidateStatus.APPROVED, CandidateStatus.RENDERED}:
                raise ValueError(f"Candidato {candidate_id} não está aprovado para renderização.")
            return chosen
        return [c for c in approved if c.status == CandidateStatus.APPROVED] or approved

    @staticmethod
    def _step_name(fmt: OutputFormat, candidate_id: str | None) -> str:
        fmt_val = str(getattr(fmt, "value", fmt)).replace(":", "x")
        if candidate_id:
            return f"render:{fmt_val}:{candidate_id}"
        return f"render:{fmt_val}"

    @staticmethod
    def _output_dir(project: Project, fmt: OutputFormat) -> Path:
        return Path(project.workspace_dir) / "exports" / RenderService._format_folder(fmt)

    @staticmethod
    def _commentary_path(project: Project, candidate_id: str) -> Path | None:
        """Caminho opcional do `commentary.wav` por candidato (Fase 5, voz humana/externa)."""
        if not bool(getattr(project.settings, "commentary_enabled", True)):
            return None
        path = Path(project.workspace_dir) / "commentary" / f"{candidate_id}.wav"
        return path if path.exists() else None

    @staticmethod
    def _upsert_render_result(
        project: Project,
        candidate_id: str,
        fmt: OutputFormat,
        kind: RenderKind = RenderKind.CLIP,
        candidate_ids: list[str] | None = None,
        order: list[str] | None = None,
        transition: str | None = None,
    ) -> RenderResult:
        for render in project.renders:
            if (
                render.candidate_id == candidate_id
                and render.format == fmt
                and render.render_kind == kind
            ):
                if candidate_ids is not None:
                    render.candidate_ids = list(candidate_ids)
                if order is not None:
                    render.order = list(order)
                if transition is not None:
                    render.transition = transition
                return render
        render = RenderResult(
            candidate_id=candidate_id,
            format=fmt,
            status=RenderStatus.PENDING,
            render_kind=kind,
            candidate_ids=list(candidate_ids or []),
            order=list(order or []),
            transition=transition,
        )
        project.renders.append(render)
        return render

    def _renders_exist(
        self, project: Project, candidates: list[ClipCandidate], fmt: OutputFormat
    ) -> bool:
        for candidate in candidates:
            render = next(
                (
                    r
                    for r in project.renders
                    if r.candidate_id == candidate.id
                    and r.format == fmt
                    and r.render_kind == RenderKind.CLIP
                ),
                None,
            )
            if not render or render.status != RenderStatus.DONE or not render.video_path:
                return False
            if not Path(render.video_path).exists():
                return False
        return True

    @staticmethod
    def _render_artifact_path(project: Project, candidate_id: str, fmt: OutputFormat) -> str:
        folder = "9x16" if fmt == OutputFormat.VERTICAL_9_16 else "16x9"
        return str(Path(project.workspace_dir) / "exports" / folder / f"{candidate_id}.mp4")

    def _cache_key(
        self, project: Project, candidates: list[ClipCandidate], fmt: OutputFormat
    ) -> str:
        payload = {
            "step": "render",
            "format": str(getattr(fmt, "value", fmt)),
            "candidates": [
                {
                    "id": c.id,
                    "start": c.start,
                    "end": c.end,
                    "title": c.title,
                    "editorial_headline": c.editorial_headline,
                    "description": c.description,
                    "hashtags": c.hashtags,
                    "crop_x": c.crop_x,
                    "crop_vertical_bias": c.crop_vertical_bias,
                    "subtitle_overrides": [
                        override.model_dump(mode="json") for override in c.subtitle_overrides
                    ],
                }
                for c in candidates
            ],
            "subtitle_style": project.settings.subtitle_style,
            "subtitle_words_per_line": project.settings.subtitle_words_per_line,
            "zoom_enabled": project.settings.zoom_enabled,
            "zoom_strength": project.settings.zoom_strength,
            "zoom_max_pulses": project.settings.zoom_max_pulses,
            "jump_cut_enabled": project.settings.jump_cut_enabled,
            "jump_cut_silence_s": project.settings.jump_cut_silence_s,
            "jump_cut_padding_s": project.settings.jump_cut_padding_s,
            "auto_crop_enabled": project.settings.auto_crop_enabled,
            "crop_mode": project.settings.crop_mode,
            "crop_sample_fps": project.settings.crop_sample_fps,
            "crop_smooth_window": project.settings.crop_smooth_window,
            "compilation_enabled": project.settings.compilation_enabled,
            "compilation_strategy": project.settings.compilation_strategy,
            "compilation_transition": project.settings.compilation_transition,
            "compilation_transition_s": project.settings.compilation_transition_s,
            "audio_normalize_enabled": project.settings.audio_normalize_enabled,
            "audio_target_lufs": project.settings.audio_target_lufs,
            "audio_true_peak": project.settings.audio_true_peak,
            "audio_lra": project.settings.audio_lra,
            "rights_license": project.settings.rights_license,
            "rights_attribution": project.settings.rights_attribution,
            "rights_auto_credit": project.settings.rights_auto_credit,
            "compliance_enabled": project.settings.compliance_enabled,
            "compliance_strict": project.settings.compliance_strict,
            "compliance_min_duration_s": project.settings.compliance_min_duration_s,
            "compliance_min_short_side": project.settings.compliance_min_short_side,
            "compliance_lufs_tolerance": project.settings.compliance_lufs_tolerance,
            "compliance_end_card_s": project.settings.compliance_end_card_s,
            "provenance_secret_configured": bool(ProvenanceService().secret),
        }
        if project.source.local_video_path:
            source = Path(project.source.local_video_path)
            if source.exists():
                payload["source"] = file_signature(source)
        if project.artifacts.transcript_words_json:
            words_path = Path(project.artifacts.transcript_words_json)
            if words_path.exists():
                payload["words"] = file_signature(words_path)
        return sha256_json(payload)

    @staticmethod
    def _write_clip_srt(
        project: Project,
        clip_start: float,
        clip_end: float,
        out_path: Path,
        kept_segments: list[KeptSegment] | None = None,
    ) -> None:
        entries: list[tuple[float, float, str]] = []
        transcript = project.transcript
        if transcript:
            for segment in transcript.segments:
                if segment.end <= clip_start or segment.start >= clip_end:
                    continue
                start = max(0.0, segment.start - clip_start)
                end = max(start, min(clip_end, segment.end) - clip_start)
                text = (segment.text or "").strip()
                if not text:
                    continue
                for mapped_start, mapped_end in remap_interval(start, end, kept_segments):
                    entries.append((mapped_start, mapped_end, text))
        entries.sort(key=lambda entry: (entry[0], entry[1]))
        out_path.write_text(format_srt(entries), encoding="utf-8")
