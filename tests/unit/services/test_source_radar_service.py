import json
from pathlib import Path

from core.domain.enums import InputType
from core.domain.project import ProjectSettings
from core.services.source_radar_service import SourceRadarService
from core.services.workspace_service import WorkspaceService


def _project(tmp_path: Path):
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(rights_license="own", rights_channel="Meu Canal"),
    )
    project.source.title = "Fonte própria"
    project.source.channel = "Meu Canal"
    project.source.duration_s = 900.0
    info_path = Path(project.workspace_dir) / "source" / "info.json"
    info_path.write_text(
        json.dumps(
            {
                "upload_date": "20261101",
                "view_count": 50_000,
                "channel": "Meu Canal",
            }
        ),
        encoding="utf-8",
    )
    project.artifacts.source_info_json = str(info_path)
    ws.save_project(project)
    return ws, project


def test_source_radar_service_writes_artifact_and_caches(tmp_path: Path, monkeypatch) -> None:
    import core.services.source_radar_service as mod

    ws, project = _project(tmp_path)
    calls = {"count": 0}
    original = mod.evaluate_source_radar

    def wrapped(*args, **kwargs):
        calls["count"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(mod, "evaluate_source_radar", wrapped)
    service = SourceRadarService(ws)

    report = service.analyze(project)
    assert calls["count"] == 1
    assert report.status == "cleared"
    assert project.steps["source_radar"].status == "completed"
    assert project.artifacts.source_radar_json
    payload = json.loads(Path(project.artifacts.source_radar_json).read_text(encoding="utf-8"))
    assert payload["score"] == report.score

    cached = service.analyze(project)
    assert calls["count"] == 1
    assert cached.checked_at == report.checked_at


def test_source_radar_service_survives_invalid_info(tmp_path: Path) -> None:
    ws, project = _project(tmp_path)
    Path(project.artifacts.source_info_json or "").write_text("{invalido", encoding="utf-8")

    report = SourceRadarService(ws).analyze(project, force=True)

    assert report.status in {"cleared", "needs_review"}
    assert project.artifacts.source_radar_json
