from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from core.config import get_settings
from core.utils import process_registry

logger = logging.getLogger(__name__)

_current_job_id: ContextVar[str | None] = ContextVar("opencut_job_id", default=None)


@dataclass
class Job:
    id: str
    project_id: str
    kind: str
    status: str = "queued"
    stage: str = "Na fila"
    progress: float = 0.0
    message: str = ""
    logs: list[str] = field(default_factory=list)
    log_path: str | None = None
    error: str | None = None
    cancelled: bool = False
    cancel_event: threading.Event = field(
        default_factory=threading.Event, repr=False, compare=False
    )
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def append_log(self, line: str) -> None:
        with self._lock:
            self.logs.append(line)
            if len(self.logs) > 500:
                del self.logs[:-500]
            if self.log_path:
                try:
                    with open(self.log_path, "a", encoding="utf-8") as handle:
                        handle.write(f"{line}\n")
                except OSError:
                    self.log_path = None

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            logs = list(self.logs)
            log_path = self.log_path
        return {
            "id": self.id,
            "project_id": self.project_id,
            "kind": self.kind,
            "status": self.status,
            "cancelled": self.cancelled,
            "stage": self.stage,
            "progress": round(self.progress, 1),
            "message": self.message,
            "logs": logs,
            "log_path": log_path,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class JobLogHandler(logging.Handler):
    """Anexa logs do core ao job ativo na thread atual."""

    def __init__(self, manager: JobManager) -> None:
        super().__init__(level=logging.INFO)
        self.manager = manager
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s - %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        job_id = _current_job_id.get()
        if not job_id:
            return
        job = self.manager.get(job_id)
        if job is None:
            return
        job.append_log(self.format(record))


def update_job(job: Job, stage: str, progress: float, message: str | None = None) -> None:
    """Atualiza progresso do job a partir da rotina executada."""
    job.stage = stage
    job.progress = max(0.0, min(100.0, float(progress)))
    if message is not None:
        job.message = message
    job.updated_at = datetime.now(UTC)


class JobManager:
    """Fila simples de jobs em background, sem alterar o core."""

    def __init__(
        self,
        max_workers: int = 1,
        workspaces_dir: Path | None = None,
        max_jobs: int = 300,
        retention_hours: int = 72,
    ) -> None:
        self._jobs: dict[str, Job] = {}
        self._futures: dict[str, Future[Any]] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="opencut-web"
        )
        self.workspaces_dir = workspaces_dir
        self.max_jobs = max(1, max_jobs)
        self.retention = timedelta(hours=max(1, retention_hours))
        self.handler = JobLogHandler(self)

    def install_logging(self, logger_instance: logging.Logger | None = None) -> None:
        target = logger_instance or logging.getLogger()
        if any(isinstance(existing, JobLogHandler) for existing in target.handlers):
            return
        target.addHandler(self.handler)

    def submit(
        self,
        project_id: str,
        kind: str,
        fn: Callable[[Job], Any],
        *,
        stage: str = "Iniciando",
        progress: float = 0.0,
    ) -> Job:
        job = Job(
            id=uuid.uuid4().hex[:12],
            project_id=project_id,
            kind=kind,
            stage=stage,
            progress=progress,
            message="Na fila",
        )
        job.log_path = self._prepare_log_path(project_id, job.id)
        if job.log_path:
            job.append_log(f"{datetime.now(UTC).isoformat()} job={job.id} kind={kind} criado")
        with self._lock:
            self._jobs[job.id] = job
        self._prune()
        future = self._executor.submit(self._run, job, fn)
        with self._lock:
            self._futures[job.id] = future
        return job

    def _prepare_log_path(self, project_id: str, job_id: str) -> str | None:
        if self.workspaces_dir is None:
            return None
        root = self.workspaces_dir.resolve()
        target = (root / project_id / "logs" / f"{job_id}.log").resolve()
        if not target.is_relative_to(root):
            return None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        except OSError:
            logger.warning("Não foi possível criar log persistente para o job %s", job_id)
            return None
        return str(target)

    def _prune(self) -> None:
        cutoff = datetime.now(UTC) - self.retention
        with self._lock:
            stale = [
                job_id
                for job_id, job in self._jobs.items()
                if job.status in {"done", "failed"} and job.updated_at < cutoff
            ]
            for job_id in stale:
                self._forget(job_id)
            overflow = len(self._jobs) - self.max_jobs
            if overflow > 0:
                finished = sorted(
                    (job for job in self._jobs.values() if job.status in {"done", "failed"}),
                    key=lambda job: job.updated_at,
                )
                for job in finished[:overflow]:
                    self._forget(job.id)

    def _forget(self, job_id: str) -> None:
        self._jobs.pop(job_id, None)
        self._futures.pop(job_id, None)

    def _run(self, job: Job, fn: Callable[[Job], Any]) -> Any:
        token = _current_job_id.set(job.id)
        proc_token = process_registry.set_current_job(job.id)
        try:
            job.status = "running"
            job.updated_at = datetime.now(UTC)
            result = fn(job)
            if job.cancel_event.is_set() or job.cancelled:
                job.status = "cancelled"
                job.stage = "Cancelado"
                job.message = "Cancelado"
                job.append_log("Job cancelado.")
                return None
            self._apply_result(job, result)
            job.status = "done"
            job.stage = "Concluído"
            job.progress = 100.0
            job.message = job.message or "Concluído"
            return result
        except Exception as exc:
            if job.cancel_event.is_set() or job.cancelled:
                job.status = "cancelled"
                job.stage = "Cancelado"
                job.message = "Cancelado"
                job.append_log("Job cancelado; subprocessos encerrados.")
                return None
            job.status = "failed"
            job.error = str(exc)
            job.message = str(exc)
            job.append_log(f"ERRO: {exc}")
            logger.exception("Job %s falhou", job.id)
            raise
        finally:
            job.updated_at = datetime.now(UTC)
            _current_job_id.reset(token)
            process_registry.reset_current_job(proc_token)

    @staticmethod
    def _apply_result(job: Job, result: Any) -> None:
        if result is None:
            return
        status = getattr(result, "status", None)
        if status is not None:
            status_value = getattr(status, "value", status)
            job.message = f"{job.message} · Status: {status_value}".strip(" ·")
        steps = getattr(result, "steps", None) or {}
        messages = [
            f"{name}: {record.message}"
            for name, record in steps.items()
            if getattr(record, "message", None)
        ]
        if messages:
            job.append_log("Etapas: " + " | ".join(messages[-5:]))

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list_by_project(self, project_id: str) -> list[Job]:
        with self._lock:
            jobs = [job for job in self._jobs.values() if job.project_id == project_id]
        return sorted(jobs, key=lambda job: job.created_at, reverse=True)

    def list_all(self) -> list[Job]:
        with self._lock:
            jobs = list(self._jobs.values())
        return sorted(jobs, key=lambda job: job.created_at, reverse=True)

    def wait(self, job_id: str, timeout: float | None = None) -> Any:
        with self._lock:
            future = self._futures.get(job_id)
        if future is None:
            raise KeyError(f"Job não encontrado: {job_id}")
        return future.result(timeout=timeout)

    def cancel(self, job_id: str) -> bool:
        """Cancelamento limpo: sinaliza + mata subprocessos do job + cancela fila."""
        with self._lock:
            job = self._jobs.get(job_id)
            future = self._futures.get(job_id)
        if job is None:
            return False
        job.cancelled = True
        job.cancel_event.set()
        job.status = "cancelled"
        job.stage = "Cancelado"
        job.updated_at = datetime.now(UTC)
        job.append_log("Cancelamento solicitado.")
        process_registry.kill_job(job_id)
        if future is not None and not future.done():
            future.cancel()
        return True

    def shutdown(self) -> None:
        # mata subprocessos filhos (FFmpeg/yt-dlp) -> sem órfãos
        process_registry.kill_all()
        with self._lock:
            for job in self._jobs.values():
                if job.status in {"queued", "running"}:
                    job.cancelled = True
                    job.cancel_event.set()
        self._executor.shutdown(wait=False, cancel_futures=True)


_manager: JobManager | None = None


def get_job_manager() -> JobManager:
    global _manager
    if _manager is None:
        settings = get_settings()
        _manager = JobManager(
            max_workers=max(1, settings.max_concurrent_jobs),
            workspaces_dir=settings.workspaces_dir,
        )
        _manager.install_logging()
    return _manager
