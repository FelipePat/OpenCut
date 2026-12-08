from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

import web.api as web_api
import web.app as web_app
from core.config import Settings
from core.domain.candidate import ClipCandidate
from core.domain.enums import CandidateStatus, InputType, OutputFormat, ProjectStatus, RenderStatus
from core.domain.project import Project
from core.domain.render import RenderResult
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp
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
def api_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ws = WorkspaceService(tmp_path / "workspaces")
    manager = JobManager()
    monkeypatch.setattr(web_api, "get_ws", lambda: ws)
    monkeypatch.setattr(web_api, "get_job_manager", lambda: manager)
    monkeypatch.setattr(web_api, "IngestService", lambda service_ws: FakeIngestService(service_ws))
    monkeypatch.setattr(
        web_api, "TranscribeService", lambda service_ws: FakeTranscribeService(service_ws)
    )
    monkeypatch.setattr(web_api, "CurateService", lambda service_ws: FakeCurateService(service_ws))
    monkeypatch.setattr(web_api, "RenderService", lambda service_ws: FakeRenderService(service_ws))
    with TestClient(web_app.app) as client:
        yield client, ws, manager
    manager.shutdown()


def test_api_pipeline_review_render_download_and_delete(api_env) -> None:
    client, ws, manager = api_env

    health = client.get("/api/health").json()
    assert health["ok"] is True
    assert health["components"]["ffmpeg"]["ok"] is True
    assert health["components"]["templates"]["ok"] is True
    config = client.get("/api/config").json()
    assert "workspaces_dir" in config
    assert config["llm_provider"]
    assert client.get("/api/projects").json() == {"projects": []}

    created = client.post(
        "/api/projects",
        data={
            "url": "https://www.youtube.com/watch?v=teste",
            "format": "9:16",
            "title_hint": "Entrevista Teste",
        },
    )
    assert created.status_code == 202
    payload = created.json()
    assert payload["job_id"]
    assert payload["project"]["source"]["input_type"] == "youtube_url"
    assert payload["project"]["title"] == "Entrevista Teste"
    project_id = payload["project"]["project_id"]
    manager.wait(payload["job_id"], timeout=10)

    projects = client.get("/api/projects").json()["projects"]
    assert len(projects) == 1
    assert projects[0]["project_id"] == project_id
    assert projects[0]["status"] == ProjectStatus.INGESTED.value
    assert projects[0]["duration_s"] == 60.0

    detail = client.get(f"/api/projects/{project_id}").json()
    assert detail["source_video_url"] is None
    assert detail["transcript_available"] is False
    assert "transcript" not in detail
    assert detail["jobs"][0]["status"] == "done"

    started = client.post(
        f"/api/projects/{project_id}/run",
        json={"approve_all": False, "skip_render": True},
    )
    assert started.status_code == 200
    manager.wait(started.json()["job_id"], timeout=10)

    analyzed = ws.load_project(project_id)
    assert analyzed.status == ProjectStatus.ANALYZED
    assert analyzed.candidates[0].status == CandidateStatus.SUGGESTED

    approved = client.post(f"/api/projects/{project_id}/candidates/clip_001/approve")
    assert approved.json()["status"] == CandidateStatus.APPROVED.value

    reviewable = ws.load_project(project_id)
    reviewable.transcript = Transcript(
        language="pt",
        segments=[TranscriptSegment(start=5.0, end=8.0, text="ola mundo teste")],
        words=[
            WordTimestamp(start=5.0, end=5.5, text="ola"),
            WordTimestamp(start=5.5, end=6.0, text="mundo"),
            WordTimestamp(start=6.0, end=6.5, text="teste"),
        ],
    )
    ws.save_project(reviewable)

    subtitles = client.get(f"/api/projects/{project_id}/candidates/clip_001/subtitles")
    assert subtitles.status_code == 200
    cues = subtitles.json()["cues"]
    assert cues and cues[0]["text"] == "ola mundo teste"
    saved = client.post(
        f"/api/projects/{project_id}/candidates/clip_001/subtitles",
        json={"overrides": [{"source_start": cues[0]["source_start"], "text": "olá corrigido"}]},
    )
    assert saved.status_code == 200
    assert saved.json()["cues"][0]["edited_text"] == "olá corrigido"

    updated = client.post(
        f"/api/projects/{project_id}/candidates/clip_001/update",
        json={
            "start": 6.0,
            "end": 26.0,
            "title": "Novo título",
            "editorial_headline": "Headline revisada",
            "crop_x": 0.7,
            "crop_vertical_bias": 0.15,
            "hashtags": ["#canal"],
        },
    )
    assert updated.status_code == 200
    edited = ws.load_project(project_id).candidates[0]
    assert edited.crop_x == 0.7
    assert edited.crop_vertical_bias == 0.15
    assert edited.editorial_headline == "Headline revisada"

    patched = client.patch(
        f"/api/projects/{project_id}/settings",
        json={"audio_target_lufs": -16.0, "default_format": "16:9"},
    )
    assert patched.status_code == 200
    assert patched.json()["project"]["settings"]["audio_target_lufs"] == -16.0

    rendered = client.post(
        f"/api/projects/{project_id}/render",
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
    render_job_id = rendered.json()["job_id"]
    manager.wait(render_job_id, timeout=10)

    final = ws.load_project(project_id)
    assert final.status == ProjectStatus.RENDERED
    assert final.renders[0].status == RenderStatus.DONE

    render_detail = client.get(f"/api/projects/{project_id}").json()
    artifacts = render_detail["render_artifacts"]
    assert {artifact["label"] for artifact in artifacts} >= {"MP4", "SRT", "ASS", "Thumbnail"}
    assert render_detail["thumbnail_url"]
    video = next(artifact for artifact in artifacts if artifact["label"] == "MP4")
    downloaded = client.get(video["url"])
    assert downloaded.status_code == 200
    assert downloaded.headers["content-disposition"].startswith("inline")
    assert downloaded.text == "conteudo de teste"

    job = client.get(f"/api/jobs/{render_job_id}").json()
    assert job["status"] == "done"
    assert job["progress"] == 100.0

    all_jobs = client.get("/api/jobs").json()["jobs"]
    assert any(item["id"] == render_job_id for item in all_jobs)
    project_jobs = client.get(f"/api/jobs?project_id={project_id}").json()["jobs"]
    assert {item["project_id"] for item in project_jobs} == {project_id}

    deleted = client.delete(f"/api/projects/{project_id}")
    assert deleted.status_code == 200
    assert client.get("/api/projects").json() == {"projects": []}
    with pytest.raises(FileNotFoundError):
        ws.load_project(project_id)


def test_api_create_accepts_local_file_and_validates_source(api_env) -> None:
    client, ws, manager = api_env

    invalid = client.post("/api/projects", data={"format": "9:16"})
    assert invalid.status_code == 400

    invalid_both = client.post(
        "/api/projects",
        data={"url": "https://www.youtube.com/watch?v=teste"},
        files={"file": ("video.mp4", b"conteudo", "video/mp4")},
    )
    assert invalid_both.status_code == 400

    created = client.post(
        "/api/projects",
        data={
            "format": "16:9",
            "language": "pt",
            "auto_crop": "false",
            "title_hint": "Projeto Local",
        },
        files={"file": ("video.mp4", b"conteudo", "video/mp4")},
    )
    assert created.status_code == 202
    payload = created.json()
    assert payload["project"]["source"]["input_type"] == "local_file"
    assert payload["project"]["title"] == "Projeto Local"
    assert payload["project"]["settings"]["language"] == "pt"
    assert payload["project"]["settings"]["auto_crop_enabled"] is False
    manager.wait(payload["job_id"], timeout=10)

    project = ws.load_project(payload["project"]["project_id"])
    assert project.source.local_video_path
    assert Path(project.source.local_video_path).read_bytes() == b"conteudo"
    detail = client.get(f"/api/projects/{project.project_id}").json()
    assert detail["source_video_url"]
    assert client.get(detail["source_video_url"]).content == b"conteudo"


def test_api_rights_report_returns_summary_and_artifact(api_env) -> None:
    client, _ws, manager = api_env

    created = client.post(
        "/api/projects",
        data={"url": "https://www.youtube.com/watch?v=teste", "format": "9:16"},
    )
    project_id = created.json()["project"]["project_id"]
    manager.wait(created.json()["job_id"], timeout=10)

    started = client.post(
        f"/api/projects/{project_id}/run",
        json={"approve_all": True, "skip_render": True},
    )
    manager.wait(started.json()["job_id"], timeout=10)

    response = client.get(f"/api/projects/{project_id}/rights")

    assert response.status_code == 200
    data = response.json()
    assert data["summary"]
    assert data["report"]["project_id"] == project_id
    assert data["report"]["flags"]
    assert data["artifact_url"]
    assert client.get(data["artifact_url"]).status_code == 200


def test_api_rejects_project_outside_workspaces(api_env, tmp_path: Path) -> None:
    client, _ws, _manager = api_env
    external = WorkspaceService(tmp_path / "external")
    project = external.create_project(origin="fake.mp4", input_type=InputType.LOCAL_FILE)

    by_id = client.get(f"/api/projects/{quote(project.project_id, safe='')}")
    by_path = client.get(f"/api/projects/{quote(project.workspace_dir, safe='')}")

    assert by_id.status_code == 404
    assert by_path.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"data": {"url": "[https://youtu.be/abc](https://youtu.be/abc)"}},
        {"files": {"file": ("roteiro.txt", b"conteudo", "text/plain")}},
    ],
)
def test_api_rejects_invalid_source_without_creating_workspace(api_env, payload) -> None:
    client, ws, _manager = api_env

    response = client.post("/api/projects", **payload)

    assert response.status_code == 400
    assert ws.list_projects() == []


def test_api_rejects_upload_over_limit_and_cleans_workspace(api_env, monkeypatch) -> None:
    client, ws, _manager = api_env
    monkeypatch.setattr(
        web_api,
        "get_settings",
        lambda: Settings(OPENCUT_MAX_UPLOAD_MB=1),
    )
    oversized = b"x" * (1024 * 1024 + 1)

    response = client.post(
        "/api/projects",
        files={"file": ("video.mp4", oversized, "video/mp4")},
    )

    assert response.status_code == 413
    assert ws.list_projects() == []
