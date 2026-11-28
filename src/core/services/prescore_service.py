import json
import logging
from pathlib import Path

from core.adapters.scoring.local_scorer import score_windows
from core.config import Settings, get_settings
from core.domain.project import AnalysisResult, Project
from core.pipeline.cache import (
    mark_step_completed,
    mark_step_running,
    should_skip_step,
)
from core.services.workspace_service import WorkspaceService
from core.utils.hashing import file_signature, sha256_json
from core.utils.paths import ensure_dir

logger = logging.getLogger(__name__)

STEP_NAME = "prescore"


class PrescoreService:
    """Pré-seleciona janelas localmente antes de chamar o Gemini."""

    def __init__(
        self,
        workspace_service: WorkspaceService,
        settings: Settings | None = None,
    ) -> None:
        self.ws = workspace_service
        self.settings = settings or get_settings()

    def score(self, project: Project, force: bool = False) -> Project:
        project.analysis = project.analysis or AnalysisResult()

        if not self.settings.prescore_enabled:
            project.analysis.preferred_windows = []
            return project

        cache_key = self._cache_key(project)
        if should_skip_step(project, STEP_NAME, cache_key, force):
            return project

        mark_step_running(project, STEP_NAME, cache_key, self.ws)
        try:
            if project.transcript is None:
                raise RuntimeError("Projeto não possui transcrição para pré-score.")
            ranked = score_windows(
                project.transcript,
                float(project.settings.min_clip_s),
                float(project.settings.max_clip_s),
            )
            limit = max(
                1, int(project.settings.max_candidates) * int(self.settings.prescore_multiplier)
            )
            selected = [
                window
                for window in ranked
                if window.local_score >= float(self.settings.prescore_min_score)
            ][:limit]
            if not selected:
                selected = ranked[:limit]

            project.analysis.preferred_windows = selected
            artifacts_dir = ensure_dir(Path(project.workspace_dir) / "analysis")
            heuristics_path = artifacts_dir / "heuristics.json"
            heuristics_path.write_text(
                json.dumps(
                    {
                        "version": self.settings.prescore_version,
                        "multiplier": self.settings.prescore_multiplier,
                        "min_score": self.settings.prescore_min_score,
                        "windows": [window.model_dump(mode="json") for window in selected],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            project.artifacts.heuristics_json = str(heuristics_path)
            mark_step_completed(
                project,
                STEP_NAME,
                self.ws,
                artifacts={"heuristics_json": str(heuristics_path)},
                message=f"{len(selected)} janela(s) pré-selecionada(s)",
            )
            logger.info(
                "Pre-score completed for %s: %d window(s)",
                project.project_id,
                len(selected),
            )
            return project
        except Exception as exc:
            # Pré-score é otimização: nunca deve impedir a análise com Gemini.
            logger.warning("Pre-score failed for %s: %s", project.project_id, exc)
            project.analysis.preferred_windows = []
            mark_step_completed(
                project,
                STEP_NAME,
                self.ws,
                message="fallback para transcrição completa",
            )
            return project

    def _cache_key(self, project: Project) -> str:
        payload: dict[str, object] = {
            "step": STEP_NAME,
            "version": self.settings.prescore_version,
            "enabled": self.settings.prescore_enabled,
            "multiplier": self.settings.prescore_multiplier,
            "min_score": self.settings.prescore_min_score,
            "min_clip_s": project.settings.min_clip_s,
            "max_clip_s": project.settings.max_clip_s,
            "max_candidates": project.settings.max_candidates,
        }
        for key, path_str in {
            "words": project.artifacts.transcript_words_json,
            "segments": project.artifacts.transcript_segments_json,
        }.items():
            if path_str:
                path = Path(path_str)
                payload[key] = file_signature(path) if path.exists() else path_str
        return sha256_json(payload)
