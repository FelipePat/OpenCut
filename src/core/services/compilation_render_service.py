from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.adapters.media.ffmpeg_renderer import FFmpegRenderer
from core.adapters.subtitles.ass_karaoke_builder import AssKaraokeBuilder
from core.domain.candidate import ClipCandidate
from core.domain.compilation import (
    CompilationPlan,
    CompilationTransition,
    RenderKind,
    parse_transition,
)
from core.domain.enums import OutputFormat, RenderStatus, StepStatus
from core.domain.project import Project
from core.pipeline.cache import mark_step_completed, mark_step_running, should_skip_step
from core.services.compilation_service import CompilationService
from core.services.provenance_service import ProvenanceService
from core.services.workspace_service import WorkspaceService
from core.utils.hashing import sha256_json
from core.utils.paths import ensure_dir
from core.utils.time_remap import remap_interval
from core.utils.timecode import format_srt

logger = logging.getLogger(__name__)


@dataclass
class CompilationRenderOutcome:
    artifacts: dict[str, str]
    warning: str | None = None


class CompilationRenderService:
    """Renders the long-form compilation after individual clips are ready."""

    def __init__(self, workspace_service: WorkspaceService) -> None:
        self.ws = workspace_service

    def render(
        self,
        *,
        project: Project,
        candidates: list[ClipCandidate],
        plans_by_id: dict[str, Any],
        video_paths: dict[str, Path],
        fmt: OutputFormat,
        transition: CompilationTransition | str | None,
        transition_s: float | None,
        order: list[str] | None,
        force: bool,
        render_cache_key: str,
        artifacts: dict[str, str],
    ) -> CompilationRenderOutcome:
        transcript = project.transcript
        if transcript is None:
            raise RuntimeError("Projeto não possui transcrição para gerar legendas da compilação.")

        effective_order = list(order or project.compilation_order or [c.id for c in candidates])
        project.compilation_order = effective_order
        effective_transition = parse_transition(
            transition or project.settings.compilation_transition
        )
        effective_transition_s = float(
            transition_s if transition_s is not None else project.settings.compilation_transition_s
        )
        transition_value = str(getattr(effective_transition, "value", effective_transition))
        provenance = ProvenanceService()
        compilation_digest = provenance.digest(
            {
                "kind": "compilation",
                "project_id": project.project_id,
                "order": effective_order,
                "transition": transition_value,
                "clips": [str(path) for path in video_paths.values()],
            }
        )

        step_name = self._step_name(fmt)
        cache_key = self._cache_key(
            project,
            render_cache_key,
            effective_order,
            effective_transition,
            effective_transition_s,
            compilation_digest,
        )
        out_dir = self._output_dir(project, fmt)
        ensure_dir(out_dir)

        if should_skip_step(project, step_name, cache_key, force) and self._exists(project, fmt):
            cached = project.steps.get(step_name)
            if cached:
                artifacts.update(cached.artifacts)
            logger.info("Compilation step cache hit for %s (%s)", project.project_id, step_name)
            return CompilationRenderOutcome(artifacts=dict(cached.artifacts) if cached else {})

        mark_step_running(project, step_name, cache_key, self.ws)
        try:
            plan = CompilationService().build_plan(
                project=project,
                candidates=candidates,
                edits=plans_by_id,
                video_paths=video_paths,
                output_format=fmt,
                transition=effective_transition,
                transition_s=effective_transition_s,
                strategy=project.settings.compilation_strategy,
                manual_order=effective_order,
            )
            plan_path = (
                Path(project.workspace_dir)
                / "analysis"
                / f"compilation.{self._format_folder(fmt)}.json"
            )
            project.artifacts.compilation_plan_json = CompilationService.save_plan(plan, plan_path)

            ass_path = out_dir / "compilation.ass"
            srt_path = out_dir / "compilation.srt"
            AssKaraokeBuilder().build_for_timeline(
                transcript=transcript,
                clips=plan.clips,
                total_duration_s=plan.total_duration_s,
                output_path=ass_path,
                output_format=fmt,
                words_per_line=project.settings.subtitle_words_per_line,
                style_name=project.settings.subtitle_style,
            )
            self._write_srt(project, plan, srt_path)

            outputs = FFmpegRenderer().render_compilation(
                plan=plan,
                ass_path=ass_path,
                srt_path=srt_path,
                output_dir=out_dir,
                provenance_digest=compilation_digest,
            )
            record = provenance.build_compilation(
                project=project,
                order=effective_order,
                video_path=outputs.video_path,
                ass_path=outputs.ass_path,
                srt_path=outputs.srt_path,
                transition=transition_value,
                digest_input=compilation_digest,
            )
            manifest_path = out_dir / "compilation.provenance.json"
            provenance.save(record, manifest_path)
            project.artifacts.provenance_compilation_json = str(manifest_path)
            result = self._upsert_render_result(
                project,
                fmt,
                effective_order,
                transition_value,
            )
            result.status = RenderStatus.DONE
            result.error = None
            result.video_path = str(outputs.video_path)
            result.ass_path = str(outputs.ass_path)
            result.srt_path = str(outputs.srt_path)
            result.metadata_json_path = str(outputs.metadata_json_path)
            result.metadata_txt_path = str(outputs.metadata_txt_path)
            result.thumbnail_path = str(outputs.thumbnail_path) if outputs.thumbnail_path else None
            result.ffmpeg_log_path = str(outputs.ffmpeg_log_path)
            result.provenance_digest = compilation_digest
            result.audio_normalized = bool(project.settings.audio_normalize_enabled)

            compile_artifacts = self._artifacts(project, fmt)
            compile_artifacts["provenance"] = str(manifest_path)
            artifacts.update(compile_artifacts)
            self.ws.save_project(project)
            mark_step_completed(
                project,
                step_name,
                self.ws,
                artifacts=compile_artifacts,
                message=(
                    f"Compilação concluída: {len(plan.clips)} clipe(s), "
                    f"transição {transition_value}"
                ),
            )
            return CompilationRenderOutcome(artifacts=compile_artifacts)
        except Exception as exc:
            logger.exception("Compilation failed for project %s", project.project_id)
            step_record = project.steps.get(step_name)
            if step_record is not None:
                step_record.status = StepStatus.FAILED
                step_record.message = str(exc)
            result = self._upsert_render_result(
                project,
                fmt,
                effective_order,
                transition_value,
            )
            result.status = RenderStatus.FAILED
            result.error = str(exc)
            self.ws.save_project(project)
            return CompilationRenderOutcome(
                artifacts={}, warning=f"compilação não concluída: {exc}"
            )

    def _upsert_render_result(
        self,
        project: Project,
        fmt: OutputFormat,
        order: list[str],
        transition: str,
    ) -> Any:
        for render in project.renders:
            if (
                render.candidate_id == "compilation"
                and render.format == fmt
                and render.render_kind == RenderKind.COMPILATION
            ):
                render.candidate_ids = list(order)
                render.order = list(order)
                render.transition = transition
                return render
        from core.domain.render import RenderResult

        result = RenderResult(
            candidate_id="compilation",
            format=fmt,
            render_kind=RenderKind.COMPILATION,
            candidate_ids=list(order),
            order=list(order),
            transition=transition,
        )
        project.renders.append(result)
        return result

    @staticmethod
    def _format_folder(fmt: OutputFormat) -> str:
        return "9x16" if fmt == OutputFormat.VERTICAL_9_16 else "16x9"

    @classmethod
    def _output_dir(cls, project: Project, fmt: OutputFormat) -> Path:
        return Path(project.workspace_dir) / "renders" / cls._format_folder(fmt)

    @staticmethod
    def _step_name(fmt: OutputFormat) -> str:
        return f"compile:{'9x16' if fmt == OutputFormat.VERTICAL_9_16 else '16x9'}"

    @classmethod
    def _artifacts(cls, project: Project, fmt: OutputFormat) -> dict[str, str]:
        out_dir = cls._output_dir(project, fmt)
        paths = {
            "video": out_dir / "compilation.mp4",
            "ass": out_dir / "compilation.ass",
            "srt": out_dir / "compilation.srt",
            "metadata_json": out_dir / "compilation.metadata.json",
            "metadata_txt": out_dir / "compilation.metadata.txt",
            "ffmpeg_log": out_dir / "compilation.ffmpeg.log",
            "provenance": out_dir / "compilation.provenance.json",
        }
        return {name: str(path) for name, path in paths.items()}

    @staticmethod
    def _exists(project: Project, fmt: OutputFormat) -> bool:
        from core.domain.enums import RenderStatus as _RenderStatus

        result = next(
            (
                r
                for r in project.renders
                if r.candidate_id == "compilation"
                and r.format == fmt
                and r.render_kind == RenderKind.COMPILATION
                and r.status == _RenderStatus.DONE
            ),
            None,
        )
        return bool(result and result.video_path and Path(result.video_path).exists())

    @staticmethod
    def _cache_key(
        project: Project,
        render_cache_key: str,
        order: list[str],
        transition: CompilationTransition,
        transition_s: float,
        compilation_digest: str = "",
    ) -> str:
        payload = {
            "step": "compile",
            "render": render_cache_key,
            "provenance": compilation_digest,
            "order": order,
            "strategy": project.settings.compilation_strategy,
            "transition": str(getattr(transition, "value", transition)),
            "transition_s": transition_s,
            "plan": project.artifacts.compilation_plan_json,
        }
        return sha256_json(payload)

    @staticmethod
    def _write_srt(project: Project, plan: CompilationPlan, out_path: Path) -> None:
        entries: list[tuple[float, float, str]] = []
        transcript = project.transcript
        if transcript:
            for clip in plan.clips:
                for segment in transcript.segments:
                    if segment.end <= clip.source_start or segment.start >= clip.source_end:
                        continue
                    start = max(0.0, segment.start - clip.source_start)
                    end = max(start, min(clip.source_end, segment.end) - clip.source_start)
                    text = (segment.text or "").strip()
                    if not text:
                        continue
                    for mapped_start, mapped_end in remap_interval(start, end, clip.kept_segments):
                        entries.append(
                            (
                                mapped_start + clip.offset_s,
                                mapped_end + clip.offset_s,
                                text,
                            )
                        )
        entries.sort(key=lambda entry: (entry[0], entry[1]))
        ensure_dir(out_path.parent)
        out_path.write_text(format_srt(entries), encoding="utf-8")
