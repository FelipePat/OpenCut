import json
import logging
from pathlib import Path
from typing import Any

from core.adapters.scoring.source_radar import SOURCE_RADAR_VERSION, evaluate_source_radar
from core.domain.project import Project
from core.domain.source_radar import SourceRadarReport
from core.pipeline.cache import mark_step_completed, mark_step_running, should_skip_step
from core.services.workspace_service import WorkspaceService
from core.utils.hashing import file_signature, sha256_json
from core.utils.paths import ensure_dir

logger = logging.getLogger(__name__)

STEP_NAME = "source_radar"


class SourceRadarService:
    """Avalia a fonte e registra `analysis/source_radar.json` (não fatal)."""

    def __init__(self, workspace_service: WorkspaceService) -> None:
        self.ws = workspace_service

    def analyze(self, project: Project, force: bool = False) -> SourceRadarReport:
        cache_key = self._cache_key(project)
        if should_skip_step(project, STEP_NAME, cache_key, force):
            cached = self._load_cached(project)
            if cached is not None:
                return cached

        mark_step_running(project, STEP_NAME, cache_key, self.ws)
        info = self._load_source_info(project)
        report = evaluate_source_radar(project, info)

        out = Path(project.workspace_dir) / "analysis" / "source_radar.json"
        ensure_dir(out.parent)
        out.write_text(
            json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        project.artifacts.source_radar_json = str(out)
        mark_step_completed(
            project,
            STEP_NAME,
            self.ws,
            artifacts={"report": str(out)},
            message=f"score {report.score:.0f} ({report.status})",
        )
        logger.info(
            "Source radar for %s: score %.1f (%s)",
            project.project_id,
            report.score,
            report.status,
        )
        return report

    def _load_cached(self, project: Project) -> SourceRadarReport | None:
        record = project.steps.get(STEP_NAME)
        candidates = [
            project.artifacts.source_radar_json,
            record.artifacts.get("report") if record else None,
        ]
        for value in candidates:
            if not value:
                continue
            path = Path(value)
            if not path.exists():
                continue
            project.artifacts.source_radar_json = str(path)
            try:
                return SourceRadarReport.model_validate(
                    json.loads(path.read_text(encoding="utf-8"))
                )
            except Exception as exc:
                logger.warning("Source radar cache inválido (%s): %s", path, exc)
        return None

    @staticmethod
    def _load_source_info(project: Project) -> dict[str, Any] | None:
        merged: dict[str, Any] = {}
        for raw_path in (
            project.artifacts.metadata_json,
            project.artifacts.source_info_json,
        ):
            if not raw_path:
                continue
            path = Path(raw_path)
            if not path.exists():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.debug("Falha ao ler metadata %s: %s", path, exc)
                continue
            if isinstance(payload, dict):
                merged.update({key: value for key, value in payload.items() if value is not None})
        return merged or None

    @staticmethod
    def _cache_key(project: Project) -> str:
        payload: dict[str, object] = {
            "step": STEP_NAME,
            "version": SOURCE_RADAR_VERSION,
            "project_id": project.project_id,
            "origin": project.source.origin,
            "input_type": str(
                getattr(project.source.input_type, "value", project.source.input_type)
            ),
            "channel": project.source.channel,
            "title": project.source.title,
            "duration_s": project.source.duration_s,
            "rights_license": project.settings.rights_license,
            "rights_channel": project.settings.rights_channel,
        }
        for key, path_str in {
            "metadata": project.artifacts.metadata_json,
            "info": project.artifacts.source_info_json,
        }.items():
            if path_str:
                path = Path(path_str)
                payload[key] = file_signature(path) if path.exists() else path_str
        return sha256_json(payload)
