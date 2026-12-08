import json
import logging
from pathlib import Path
from typing import Any

from core.domain.candidate import ClipCandidate, SubtitleOverride
from core.domain.enums import CandidateStatus, ProjectStatus
from core.domain.project import Project
from core.services.workspace_service import WorkspaceService
from core.utils.paths import ensure_dir

logger = logging.getLogger(__name__)

# Distingue "campo ausente no PATCH" de "null explícito" (limpar o override).
_UNSET: object = object()


class ReviewService:
    def __init__(self, workspace_service: WorkspaceService) -> None:
        self.ws = workspace_service

    def ensure_reviewable(self, project: Project) -> None:
        if not project.candidates:
            raise RuntimeError(
                "Projeto não possui candidatos. Execute a etapa de analyze primeiro."
            )

    def approve(self, project: Project, candidate_id: str) -> ClipCandidate:
        c = self._get(project, candidate_id)
        c.status = CandidateStatus.APPROVED
        self._touch_project(project)
        self.ws.save_project(project)
        return c

    def reject(self, project: Project, candidate_id: str) -> ClipCandidate:
        c = self._get(project, candidate_id)
        c.status = CandidateStatus.REJECTED
        self._touch_project(project)
        self.ws.save_project(project)
        return c

    def reset_to_suggested(self, project: Project, candidate_id: str) -> ClipCandidate:
        c = self._get(project, candidate_id)
        c.status = CandidateStatus.SUGGESTED
        self._touch_project(project)
        self.ws.save_project(project)
        return c

    def update_candidate(
        self,
        project: Project,
        candidate_id: str,
        *,
        start: float | None = None,
        end: float | None = None,
        title: str | None = None,
        editorial_headline: str | None = None,
        description: str | None = None,
        hook_text: str | None = None,
        hashtags: list[str] | None = None,
        crop_x: Any = _UNSET,
        crop_vertical_bias: float | None = None,
        subtitle_overrides: list[SubtitleOverride] | None = None,
    ) -> ClipCandidate:
        c = self._get(project, candidate_id)

        new_start = c.start if start is None else float(start)
        new_end = c.end if end is None else float(end)
        self._validate_times(project, new_start, new_end)

        c.start = round(new_start, 3)
        c.end = round(new_end, 3)
        c.duration = round(c.end - c.start, 3)

        if title is not None:
            previous_title = c.title.strip()
            c.title = title.strip()[:120]
            # A UI de revisão expõe um único título; se o headline foi derivado
            # dele, acompanha a edição para o render não usar texto antigo.
            if not c.editorial_headline.strip() or c.editorial_headline.strip() == previous_title:
                c.editorial_headline = c.title
        if editorial_headline is not None:
            c.editorial_headline = editorial_headline.strip()[:120]
        if description is not None:
            c.description = description.strip()
        if hook_text is not None:
            c.hook_text = hook_text.strip()
        if hashtags is not None:
            c.hashtags = [h.strip() for h in hashtags if h and h.strip()]

        if crop_x is not _UNSET:
            if crop_x is not None and not 0.0 <= float(crop_x) <= 1.0:
                raise ValueError("Crop horizontal deve estar entre 0 e 1.")
            c.crop_x = None if crop_x is None else round(float(crop_x), 4)
        if crop_vertical_bias is not None:
            if not -0.5 <= float(crop_vertical_bias) <= 0.5:
                raise ValueError("Margem vertical do crop deve estar entre -0.5 e 0.5.")
            c.crop_vertical_bias = round(float(crop_vertical_bias), 4)
        if subtitle_overrides is not None:
            dedup: dict[float, SubtitleOverride] = {}
            for item in subtitle_overrides:
                text = " ".join(item.text.split())
                if not text:
                    continue
                key = round(float(item.source_start), 2)
                dedup[key] = SubtitleOverride(source_start=key, text=text)
            c.subtitle_overrides = [dedup[key] for key in sorted(dedup)]

        self._touch_project(project)
        self.ws.save_project(project)
        return c

    def bulk_approve(self, project: Project, candidate_ids: list[str]) -> list[ClipCandidate]:
        updated = []
        for cid in candidate_ids:
            c = self._get(project, cid)
            c.status = CandidateStatus.APPROVED
            updated.append(c)
        self._touch_project(project)
        self.ws.save_project(project)
        return updated

    def mark_reviewed(self, project: Project) -> Project:
        self.ensure_reviewable(project)
        self._touch_project(project, force_reviewed=True)
        self.ws.save_project(project)
        return project

    def generate_edit_plans(self, project: Project) -> list[Path]:
        """Generate simple edit plan JSON files for approved candidates."""
        self.ensure_reviewable(project)
        ws = Path(project.workspace_dir)
        edits_dir = ensure_dir(ws / "edits")
        plans: list[Path] = []
        approved = [c for c in project.candidates if c.status == CandidateStatus.APPROVED]
        for c in approved:
            plan = {
                "candidate_id": c.id,
                "status": str(getattr(c.status, "value", c.status)),
                "source_video": project.source.local_video_path,
                "start_s": c.start,
                "end_s": c.end,
                "duration_s": c.duration,
                "format": str(
                    getattr(
                        project.settings.default_format, "value", project.settings.default_format
                    )
                ),
                "title": c.title,
                "description": c.description,
                "hashtags": c.hashtags,
                "hook_text": c.hook_text,
                # Fase 5 — roteiros p/ voz humana + comentário externo opcional
                "opening_script": c.opening_script,
                "closing_script": c.closing_script,
                "commentary_hook": c.commentary_hook,
                "commentary_path": str(Path(project.workspace_dir) / "commentary" / f"{c.id}.wav"),
                "subtitle_style": project.settings.subtitle_style,
                "jump_cut_enabled": project.settings.jump_cut_enabled,
                "auto_crop_enabled": project.settings.auto_crop_enabled,
            }
            path = edits_dir / f"{c.id}.plan.json"
            path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
            plans.append(path)
        return plans

    @staticmethod
    def approved_candidates(project: Project) -> list[ClipCandidate]:
        return [c for c in project.candidates if c.status == CandidateStatus.APPROVED]

    @staticmethod
    def _get(project: Project, candidate_id: str) -> ClipCandidate:
        for c in project.candidates:
            if c.id == candidate_id:
                return c
        raise ValueError(f"Candidato não encontrado: {candidate_id}")

    @staticmethod
    def _validate_times(project: Project, start: float, end: float) -> None:
        if start < 0:
            raise ValueError("Início não pode ser negativo.")
        if end <= start:
            raise ValueError("Fim deve ser maior que o início.")
        duration = project.source.duration_s or (
            project.transcript.duration_s if project.transcript else None
        )
        if duration and end > duration + 0.5:
            raise ValueError(f"Fim ({end:.2f}s) excede duração do vídeo ({duration:.2f}s).")
        min_s = float(project.settings.min_clip_s)
        max_s = float(project.settings.max_clip_s)
        clip_dur = end - start
        # Allow some tolerance, but warn/validate
        if clip_dur < min_s - 0.5:
            raise ValueError(f"Duração {clip_dur:.2f}s é menor que o mínimo {min_s:.2f}s.")
        if clip_dur > max_s + 0.5:
            raise ValueError(f"Duração {clip_dur:.2f}s é maior que o máximo {max_s:.2f}s.")

    @staticmethod
    def _touch_project(project: Project, force_reviewed: bool = False) -> None:
        statuses = {c.status for c in project.candidates}
        if force_reviewed or statuses.intersection(
            {CandidateStatus.APPROVED, CandidateStatus.REJECTED}
        ):
            # Mark reviewed if user has made decisions; keep RENDERED if already rendered later
            if project.status not in {ProjectStatus.RENDERED}:
                project.status = ProjectStatus.REVIEWED
        project.touch()
