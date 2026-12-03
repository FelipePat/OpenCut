import logging
from pathlib import Path

import pytest

from web.jobs import JobManager, update_job


def test_job_runs_and_tracks_progress() -> None:
    manager = JobManager()

    def work(job):
        update_job(job, "etapa intermediária", 50, "trabalhando")
        return "ok"

    job = manager.submit("projeto", "test", work)
    assert manager.wait(job.id, timeout=5) == "ok"

    data = job.to_dict()
    assert data["status"] == "done"
    assert data["stage"] == "Concluído"
    assert data["progress"] == 100.0
    assert data["message"] == "trabalhando"
    manager.shutdown()


def test_job_failure_records_error() -> None:
    manager = JobManager()

    def work(job):
        raise RuntimeError("boom")

    job = manager.submit("projeto", "test", work)
    with pytest.raises(RuntimeError, match="boom"):
        manager.wait(job.id, timeout=5)

    assert job.status == "failed"
    assert job.error == "boom"
    assert job.message == "boom"
    manager.shutdown()


def test_logs_are_attached_to_active_job() -> None:
    manager = JobManager()
    logger = logging.getLogger("core.test.web")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(manager.handler)

    def work(job):
        update_job(job, "log", 10)
        logger.info("mensagem de teste")

    try:
        job = manager.submit("projeto", "test", work)
        manager.wait(job.id, timeout=5)
        assert any("mensagem de teste" in line for line in job.logs)
    finally:
        logger.removeHandler(manager.handler)
        manager.shutdown()


def test_job_logs_persist_to_workspace(tmp_path: Path) -> None:
    manager = JobManager(workspaces_dir=tmp_path / "workspaces")

    def work(job):
        job.append_log("linha persistida")

    job = manager.submit("projeto", "test", work)
    manager.wait(job.id, timeout=5)

    assert job.log_path is not None
    content = Path(job.log_path).read_text(encoding="utf-8")
    assert "linha persistida" in content
    assert "kind=test" in content
    manager.shutdown()


def test_job_log_path_is_skipped_outside_workspaces(tmp_path: Path) -> None:
    manager = JobManager(workspaces_dir=tmp_path / "workspaces")
    job = manager.submit("../fora", "test", lambda _job: None)
    manager.wait(job.id, timeout=5)

    assert job.log_path is None
    manager.shutdown()


def test_done_jobs_are_pruned_to_max_jobs() -> None:
    manager = JobManager(max_jobs=2)
    jobs = []
    for index in range(3):
        job = manager.submit(f"projeto-{index}", "test", lambda _job: None)
        manager.wait(job.id, timeout=5)
        jobs.append(job)

    assert manager.get(jobs[0].id) is None
    assert manager.get(jobs[2].id) is not None
    manager.shutdown()
