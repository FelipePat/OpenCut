import logging
from pathlib import Path

from core.adapters.asr.faster_whisper_transcriber import FasterWhisperTranscriber
from core.domain.enums import ProjectStatus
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

STEP_NAME = "transcribe"


class TranscribeService:
    def __init__(self, workspace_service: WorkspaceService) -> None:
        self.ws = workspace_service

    def transcribe(self, project: Project, force: bool = False, on_progress=None) -> Project:
        if not project.source.local_video_path:
            raise RuntimeError(
                "Projeto não possui mídia ingerida. Execute a etapa de ingestão primeiro."
            )

        media_path = Path(project.source.local_video_path)
        if not media_path.exists():
            raise RuntimeError(f"Mídia ingerida não encontrada: {media_path}")

        cache_key = self._cache_key(project, media_path)

        if should_skip_step(project, STEP_NAME, cache_key, force):
            logger.info("Transcribe step cache hit for project %s", project.project_id)
            if self._artifacts_exist(project):
                project.status = ProjectStatus.TRANSCRIBED
                self.ws.save_project(project)
                return project

        mark_step_running(project, STEP_NAME, cache_key, self.ws)
        # Reset status from FAILED if retrying
        if project.status == ProjectStatus.FAILED:
            project.status = ProjectStatus.INGESTED
            self.ws.save_project(project)
        try:
            transcriber = FasterWhisperTranscriber()
            try:
                import inspect

                accepts_progress = (
                    "on_progress" in inspect.signature(transcriber.transcribe).parameters
                )
            except (TypeError, ValueError):
                accepts_progress = False
            if accepts_progress:
                project = transcriber.transcribe(project, on_progress=on_progress)
            else:
                project = transcriber.transcribe(project)
            if project.transcript is None or not project.transcript.segments:
                raise RuntimeError(
                    "Nenhuma fala detectada na mídia. Verifique se o vídeo possui áudio/voz "
                    "ou ajuste OPENCUT_WHISPER_MODEL/_LANGUAGE antes de analisar."
                )
            artifacts = {
                "transcript_words_json": project.artifacts.transcript_words_json or "",
                "transcript_segments_json": project.artifacts.transcript_segments_json or "",
                "transcript_srt": project.artifacts.transcript_srt or "",
            }
            mark_step_completed(
                project, STEP_NAME, self.ws, artifacts=artifacts, message="Transcrição concluída"
            )
            project.status = ProjectStatus.TRANSCRIBED
            self.ws.save_project(project)
            logger.info("Transcribe completed for project %s", project.project_id)
            return project
        except Exception as exc:
            logger.exception("Transcribe failed for project %s", project.project_id)
            mark_step_failed(project, STEP_NAME, self.ws, str(exc))
            raise

    @staticmethod
    def _cache_key(project: Project, media_path: Path) -> str:
        payload = {
            "step": STEP_NAME,
            "media": file_signature(media_path),
            "whisper_model": project.settings.whisper_model,
            "whisper_device": project.settings.whisper_device,
            "whisper_compute_type": project.settings.whisper_compute_type,
            "language": project.settings.language,
        }
        return sha256_json(payload)

    @staticmethod
    def _artifacts_exist(project: Project) -> bool:
        paths = [
            project.artifacts.transcript_words_json,
            project.artifacts.transcript_segments_json,
            project.artifacts.transcript_srt,
        ]
        for path in paths:
            if not path or not Path(path).exists():
                return False
        return True
