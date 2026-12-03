import json
from pathlib import Path

import pytest

from core.domain.enums import InputType, ProjectStatus
from core.domain.project import PROJECT_SCHEMA_VERSION, Project, ProjectSettings, SourceAsset
from core.services.workspace_service import WorkspaceService


def test_create_and_load_project(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(),
    )

    assert project.status == ProjectStatus.CREATED
    assert project.source.input_type == InputType.YOUTUBE_URL
    project_path = tmp_path / "workspaces" / project.project_id / "project.json"
    assert project_path.exists()

    loaded = ws.load_project(project.project_id)
    assert loaded.project_id == project.project_id
    assert loaded.source.origin == project.source.origin
    assert loaded.settings.gemini_model == "gemini-2.5-flash"


def test_project_json_roundtrip(tmp_path: Path) -> None:
    project = Project(
        project_id="abc123",
        workspace_dir=str(tmp_path),
        source=SourceAsset(input_type=InputType.LOCAL_FILE, origin="/tmp/video.mp4"),
    )
    path = tmp_path / "project.json"
    path.write_text(project.model_dump_json(indent=2), encoding="utf-8")
    loaded = Project.model_validate_json(path.read_text(encoding="utf-8"))
    assert loaded.project_id == "abc123"
    assert loaded.source.origin == "/tmp/video.mp4"


def test_load_project_normalizes_missing_schema_version(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(origin="video.mp4", input_type=InputType.LOCAL_FILE)
    project_path = tmp_path / "workspaces" / project.project_id / "project.json"
    data = json.loads(project_path.read_text(encoding="utf-8"))
    data.pop("schema_version")
    project_path.write_text(json.dumps(data), encoding="utf-8")

    loaded = ws.load_project(project.project_id)

    assert loaded.schema_version == PROJECT_SCHEMA_VERSION


def test_load_project_rejects_newer_schema(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(origin="video.mp4", input_type=InputType.LOCAL_FILE)
    project_path = tmp_path / "workspaces" / project.project_id / "project.json"
    data = json.loads(project_path.read_text(encoding="utf-8"))
    data["schema_version"] = "9.0.0"
    project_path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match="mais novo"):
        ws.load_project(project.project_id)
