from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
from core.domain.candidate import ClipCandidate
from core.domain.enums import CandidateStatus, OutputFormat, ProjectStatus, RenderStatus
from core.domain.project import Project
from core.domain.render import RenderResult
from core.services.workspace_service import WorkspaceService
from web.jobs import JobManager


class FakeIngestService:
    def __init__(self, ws: WorkspaceService) -> None:
        self.ws = ws

    def ingest(self, project: Project, force: bool = False) -> Project:
        project.source.duration_s = 60.0
        project.status = ProjectStatus.INGESTED
        self.ws.save_project(project)
        return project


class FakeTranscribeService:
    def __init__(self, ws: WorkspaceService) -> None:
        self.ws = ws

    def transcribe(self, project: Project, force: bool = False) -> Project:
        project.status = ProjectStatus.TRANSCRIBED
        self.ws.save_project(project)
        return project


class FakeCurateService:
    def __init__(self, ws: WorkspaceService) -> None:
        self.ws = ws

    def analyze(self, project: Project, force: bool = False) -> Project:
        project.candidates = [
            ClipCandidate(
                id="clip_001",
                start=5.0,
                end=25.0,
                duration=20.0,
                score=90,
                title="Corte teste",
                description="Descrição",
                hashtags=["#teste"],
            )
        ]
        project.status = ProjectStatus.ANALYZED
        self.ws.save_project(project)
        return project


class FakeRenderService:
    def __init__(self, ws: WorkspaceService) -> None:
        self.ws = ws

    def render(
        self,
        project: Project,
        candidate_id: str | None = None,
        output_format: OutputFormat | None = None,
        force: bool = False,
        candidate_ids: list[str] | None = None,
        compile: bool | None = None,
        transition: str | None = None,
        transition_s: float | None = None,
        order: list[str] | None = None,
        **kwargs: object,
    ) -> Project:
        fmt = output_format or OutputFormat(project.settings.default_format)
        folder = "9x16" if fmt == OutputFormat.VERTICAL_9_16 else "16x9"
        out_dir = Path(project.workspace_dir) / "exports" / folder
        out_dir.mkdir(parents=True, exist_ok=True)
        cid = candidate_id or "clip_001"

        paths = {
            key: out_dir / f"{cid}.{suffix}"
            for key, suffix in {
                "video_path": "mp4",
                "srt_path": "srt",
                "ass_path": "ass",
                "metadata_json_path": "metadata.json",
                "metadata_txt_path": "metadata.txt",
                "thumbnail_path": "jpg",
            }.items()
        }
        for path in paths.values():
            path.write_text("conteudo de teste", encoding="utf-8")

        render = RenderResult(
            candidate_id=cid,
            format=fmt,
            status=RenderStatus.DONE,
            **{key: str(path) for key, path in paths.items()},
        )
        project.renders = [
            item
            for item in project.renders
            if not (item.candidate_id == cid and item.format == fmt)
        ] + [render]
        project.status = ProjectStatus.RENDERED
        self.ws.save_project(project)
        return project


@pytest.fixture()
def web_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ws = WorkspaceService(tmp_path / "workspaces")
    manager = JobManager()
    monkeypatch.setattr(web_app, "get_ws", lambda: ws)
    monkeypatch.setattr(web_app, "get_job_manager", lambda: manager)
    monkeypatch.setattr(web_app, "IngestService", lambda service_ws: FakeIngestService(service_ws))
    monkeypatch.setattr(
        web_app, "TranscribeService", lambda service_ws: FakeTranscribeService(service_ws)
    )
    monkeypatch.setattr(web_app, "CurateService", lambda service_ws: FakeCurateService(service_ws))
    monkeypatch.setattr(web_app, "RenderService", lambda service_ws: FakeRenderService(service_ws))
    with TestClient(web_app.app) as client:
        yield client, ws, manager
    manager.shutdown()


def _job_id_from_redirect(response) -> str:
    query = parse_qs(urlparse(response.headers["location"]).query)
    return query["job"][0]


def test_web_ui_pipeline_review_render_and_download(web_env) -> None:
    client, ws, manager = web_env

    health = client.get("/health").json()
    assert health["ok"] is True
    assert health["components"]["ffmpeg"]["ok"] is True

    created = client.post(
        "/projects",
        data={"url": "https://www.youtube.com/watch?v=teste", "format": "9:16"},
        follow_redirects=False,
    )
    assert created.status_code == 303
    manager.wait(_job_id_from_redirect(created), timeout=10)

    projects = ws.list_projects()
    assert len(projects) == 1
    project_id = projects[0].project_id
    assert projects[0].status == ProjectStatus.INGESTED

    started = client.post(
        f"/projects/{project_id}/run",
        json={"approve_all": False, "skip_render": True},
    )
    assert started.status_code == 200
    manager.wait(started.json()["job_id"], timeout=10)

    analyzed = ws.load_project(project_id)
    assert analyzed.status == ProjectStatus.ANALYZED
    assert len(analyzed.candidates) == 1
    assert analyzed.candidates[0].status == CandidateStatus.SUGGESTED

    approved = client.post(f"/projects/{project_id}/candidates/clip_001/approve")
    assert approved.json()["status"] == CandidateStatus.APPROVED.value

    updated = client.post(
        f"/projects/{project_id}/candidates/clip_001/update",
        json={"start": 6.0, "end": 26.0, "title": "Novo título", "hashtags": ["#canal"]},
    )
    assert updated.status_code == 200
    edited = ws.load_project(project_id)
    assert edited.candidates[0].start == 6.0
    assert edited.candidates[0].end == 26.0

    rendered = client.post(
        f"/projects/{project_id}/render",
        json={
            "candidate_ids": ["clip_001"],
            "format": "9:16",
            "compile": False,
            "order": ["clip_001"],
            "transition": "cut",
            "transition_s": 0.4,
        },
    )
    assert rendered.status_code == 200
    job_id = rendered.json()["job_id"]
    manager.wait(job_id, timeout=10)

    final = ws.load_project(project_id)
    assert final.status == ProjectStatus.RENDERED
    assert final.settings.compilation_transition == "cut"
    assert final.compilation_order == ["clip_001"]
    assert final.renders[0].status == RenderStatus.DONE
    video = Path(final.renders[0].video_path or "")
    assert video.exists()

    relative = video.resolve().relative_to(Path(final.workspace_dir).resolve()).as_posix()
    downloaded = client.get(f"/projects/{project_id}/files/{relative}")
    assert downloaded.status_code == 200
    assert downloaded.text == "conteudo de teste"

    job = client.get(f"/jobs/{job_id}").json()
    assert job["status"] == "done"
    assert job["progress"] == 100.0

    detail_page = client.get(f"/projects/{project_id}")
    assert detail_page.status_code == 200
    assert "Novo título" in detail_page.text
    assert "MP4" in detail_page.text

    review_page = client.get(f"/projects/{project_id}/review")
    assert review_page.status_code == 200
    assert "Revisar candidatos" in review_page.text


def test_web_app_shuts_down_job_manager(monkeypatch) -> None:
    shutdown_calls: list[bool] = []

    class FakeManager:
        def shutdown(self) -> None:
            shutdown_calls.append(True)

    monkeypatch.setattr(web_app, "get_job_manager", lambda: FakeManager())

    with TestClient(web_app.app):
        pass

    assert shutdown_calls == [True]
