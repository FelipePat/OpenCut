from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from core.domain.enums import ProjectStatus, StepStatus
from core.domain.project import Project, StepRecord
from core.services.workspace_service import WorkspaceService


class StepSkipped(Exception):
    pass


def should_skip_step(project: Project, step: str, cache_key: str, force: bool) -> bool:
    if force:
        return False
    record = project.steps.get(step)
    if not record or record.status != StepStatus.COMPLETED:
        return False
    if record.cache_key != cache_key:
        return False
    # Verify declared artifacts still exist
    for p in record.artifacts.values():
        if p and not Path(p).exists():
            return False
    return True


def mark_step_running(project: Project, step: str, cache_key: str, ws: WorkspaceService) -> None:
    record = project.steps.get(step) or StepRecord()
    record.status = StepStatus.RUNNING
    record.started_at = datetime.now(UTC)
    record.finished_at = None
    record.message = None
    record.cache_key = cache_key
    project.steps[step] = record
    ws.save_project(project)


def mark_step_completed(
    project: Project,
    step: str,
    ws: WorkspaceService,
    artifacts: dict[str, str] | None = None,
    message: str | None = None,
) -> None:
    record = project.steps.get(step) or StepRecord()
    record.status = StepStatus.COMPLETED
    record.finished_at = datetime.now(UTC)
    record.message = message
    if artifacts:
        record.artifacts = artifacts
    project.steps[step] = record
    ws.save_project(project)


def mark_step_failed(project: Project, step: str, ws: WorkspaceService, error: str) -> None:
    record = project.steps.get(step) or StepRecord()
    record.status = StepStatus.FAILED
    record.finished_at = datetime.now(UTC)
    record.message = error
    project.steps[step] = record
    project.status = ProjectStatus.FAILED
    project.errors.append(
        # lazy import to avoid circular? no, it's fine
        _make_error(step, error)
    )
    ws.save_project(project)


def _make_error(stage: str, message: str):
    from core.domain.project import PipelineError

    return PipelineError(stage=stage, message=message)
