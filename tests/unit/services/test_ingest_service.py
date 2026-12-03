import shutil
import subprocess
from pathlib import Path

import pytest

from core.domain.enums import InputType, ProjectStatus
from core.domain.project import ProjectSettings
from core.services.ingest_service import IngestService
from core.services.workspace_service import WorkspaceService


def _ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if path:
        return path
    candidates = list(
        Path.home().glob("AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/**/ffmpeg.exe")
    )
    if candidates:
        return str(candidates[0])
    pytest.skip("ffmpeg não disponível no ambiente de teste")


def _make_test_video(path: Path) -> Path:
    ffmpeg = _ffmpeg()
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=320x240:d=1",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=44100:cl=mono",
        "-t",
        "1",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(path),
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr or completed.stdout
    assert path.exists()
    return path


def test_ingest_local_file_updates_project(tmp_path: Path) -> None:
    video = _make_test_video(tmp_path / "input.mp4")
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin=str(video),
        input_type=InputType.LOCAL_FILE,
        settings=ProjectSettings(),
        title_hint="input",
    )
    project.source.title = "Título do usuário"
    ws.save_project(project)

    svc = IngestService(ws)
    project = svc.ingest(project)

    assert project.status == ProjectStatus.INGESTED
    assert project.source.title == "Título do usuário"
    assert project.source.local_video_path
    assert Path(project.source.local_video_path).exists()
    assert project.source.duration_s is not None and project.source.duration_s > 0
    assert project.artifacts.metadata_json
    assert Path(project.artifacts.metadata_json).exists()

    step = project.steps.get("ingest")
    assert step is not None
    assert (
        step.status in ("completed", "StepStatus.COMPLETED")
        or getattr(step.status, "value", None) == "completed"
    )
    assert step.cache_key

    loaded = ws.load_project(project.project_id)
    assert loaded.status == ProjectStatus.INGESTED
    assert loaded.source.local_video_path == project.source.local_video_path


def test_ingest_cache_skips_unless_force(tmp_path: Path) -> None:
    video = _make_test_video(tmp_path / "input.mp4")
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin=str(video),
        input_type=InputType.LOCAL_FILE,
        settings=ProjectSettings(),
        title_hint="input",
    )

    svc = IngestService(ws)
    p1 = svc.ingest(project)
    finished_1 = p1.steps["ingest"].finished_at

    p2 = svc.ingest(ws.load_project(p1.project_id), force=False)
    finished_2 = p2.steps["ingest"].finished_at
    assert finished_2 == finished_1

    p3 = svc.ingest(ws.load_project(p1.project_id), force=True)
    finished_3 = p3.steps["ingest"].finished_at
    assert finished_3 != finished_1
