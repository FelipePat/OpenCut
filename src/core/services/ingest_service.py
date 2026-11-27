import logging
from pathlib import Path

from core.adapters.media.local_file_source import LocalFileSource
from core.adapters.media.yt_dlp_source import YtDlpSource
from core.domain.enums import InputType, ProjectStatus
from core.domain.project import Project
from core.pipeline.cache import (
    mark_step_completed,
    mark_step_failed,
    mark_step_running,
    should_skip_step,
)
from core.services.workspace_service import WorkspaceService
from core.utils.hashing import file_signature, sha256_json

logger = logging.getLogger(__name__)

STEP_NAME = "ingest"


class IngestService:
    def __init__(self, workspace_service: WorkspaceService) -> None:
        self.ws = workspace_service

    def ingest(self, project: Project, force: bool = False) -> Project:
        cache_key = self._cache_key(project)

        if should_skip_step(project, STEP_NAME, cache_key, force):
            logger.info("Ingest step cache hit for project %s", project.project_id)
            # Ensure status reflects reality
            if project.source.local_video_path and Path(project.source.local_video_path).exists():
                project.status = ProjectStatus.INGESTED
                self.ws.save_project(project)
                return project
            # artifacts missing, fall through to re-run

        mark_step_running(project, STEP_NAME, cache_key, self.ws)
        if project.status == ProjectStatus.FAILED:
            project.status = ProjectStatus.CREATED
            self.ws.save_project(project)
        try:
            if project.source.input_type == InputType.YOUTUBE_URL:
                project = YtDlpSource().ingest(project)
            elif project.source.input_type == InputType.LOCAL_FILE:
                project = LocalFileSource().ingest(project)
            else:
                raise ValueError(f"Tipo de entrada não suportado: {project.source.input_type}")

            artifacts = {
                "local_video_path": project.source.local_video_path or "",
                "metadata_json": project.artifacts.metadata_json or "",
            }
            mark_step_completed(
                project, STEP_NAME, self.ws, artifacts=artifacts, message="Ingestão concluída"
            )
            project.status = ProjectStatus.INGESTED
            self.ws.save_project(project)
            logger.info("Ingest completed for project %s", project.project_id)
            return project
        except Exception as exc:
            logger.exception("Ingest failed for project %s", project.project_id)
            mark_step_failed(project, STEP_NAME, self.ws, str(exc))
            raise

    @staticmethod
    def _cache_key(project: Project) -> str:
        payload: dict[str, object] = {
            "step": STEP_NAME,
            "input_type": str(project.source.input_type),
            "origin": project.source.origin,
        }
        if project.source.input_type == InputType.LOCAL_FILE:
            p = Path(project.source.origin).expanduser()
            if p.exists():
                payload["file"] = file_signature(p.resolve())
        return sha256_json(payload)
