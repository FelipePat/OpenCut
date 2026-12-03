"""Testes do comando `run` com serviços substituídos por fakes."""

from pathlib import Path
from typing import Any

from typer.testing import CliRunner

import cli.app as cli_app
from core.domain.candidate import ClipCandidate
from core.domain.enums import CandidateStatus, InputType
from core.domain.project import ProjectSettings
from core.services.workspace_service import WorkspaceService

runner = CliRunner()


class FakeIngestService:
    def __init__(self, calls: list[tuple[Any, ...]]) -> None:
        self.calls = calls

    def ingest(self, project: Any, force: bool = False) -> Any:
        self.calls.append(("ingest", force))
        return project


class FakeTranscribeService:
    def __init__(self, calls: list[tuple[Any, ...]]) -> None:
        self.calls = calls

    def transcribe(self, project: Any, force: bool = False) -> Any:
        self.calls.append(("transcribe", force))
        return project


class FakeCurateService:
    def __init__(self, calls: list[tuple[Any, ...]]) -> None:
        self.calls = calls

    def analyze(self, project: Any, force: bool = False) -> Any:
        self.calls.append(("analyze", force))
        project.candidates = [
            ClipCandidate(
                id="clip_001",
                start=0.0,
                end=1.0,
                duration=1.0,
                score=90,
                title="Corte de teste",
                status=CandidateStatus.SUGGESTED,
            )
        ]
        return project


def _patch_pipeline(monkeypatch, ws: WorkspaceService, calls: list[tuple[Any, ...]]) -> None:
    monkeypatch.setattr(cli_app, "_workspace_service", lambda: ws)
    monkeypatch.setattr(cli_app, "IngestService", lambda service: FakeIngestService(calls))
    monkeypatch.setattr(cli_app, "TranscribeService", lambda service: FakeTranscribeService(calls))
    monkeypatch.setattr(cli_app, "CurateService", lambda service: FakeCurateService(calls))

    def fake_render(project_ref: str, **kwargs: Any) -> None:
        calls.append(("render", project_ref, kwargs["format"], kwargs["force"]))

    monkeypatch.setattr(cli_app, "_render_project", fake_render)


def _make_project(tmp_path: Path) -> tuple[WorkspaceService, str]:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="fake.mp4",
        input_type=InputType.LOCAL_FILE,
        settings=ProjectSettings(),
        title_hint="fake",
    )
    return ws, project.project_id


def test_run_with_yes_approves_and_renders(tmp_path: Path, monkeypatch) -> None:
    ws, project_id = _make_project(tmp_path)
    calls: list[tuple[Any, ...]] = []
    _patch_pipeline(monkeypatch, ws, calls)

    result = runner.invoke(cli_app.app, ["run", "--project", project_id, "--yes"])

    assert result.exit_code == 0, result.output
    assert calls == [
        ("ingest", False),
        ("transcribe", False),
        ("analyze", False),
        ("render", project_id, "9:16", False),
    ]
    project = ws.load_project(project_id)
    assert project.candidates[0].status == CandidateStatus.APPROVED


def test_run_skip_render_does_not_render(tmp_path: Path, monkeypatch) -> None:
    ws, project_id = _make_project(tmp_path)
    calls: list[tuple[Any, ...]] = []
    _patch_pipeline(monkeypatch, ws, calls)

    result = runner.invoke(
        cli_app.app,
        ["run", "--project", project_id, "--yes", "--skip-render", "--force"],
    )

    assert result.exit_code == 0, result.output
    assert calls == [("ingest", True), ("transcribe", True), ("analyze", True)]
    assert "Render pulado" in result.output
