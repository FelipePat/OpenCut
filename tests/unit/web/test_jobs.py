import logging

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
