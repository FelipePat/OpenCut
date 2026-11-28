import json
from pathlib import Path

import pytest

from core.domain.enums import InputType, ProjectStatus
from core.domain.project import ProjectSettings
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp
from core.services.prescore_service import PrescoreService
from core.services.workspace_service import WorkspaceService


def _make_project(tmp_path: Path) -> tuple[WorkspaceService, object]:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(min_clip_s=20.0, max_clip_s=75.0, max_candidates=4),
    )
    tdir = Path(project.workspace_dir) / "transcripts"
    tdir.mkdir(parents=True, exist_ok=True)
    segments = [
        TranscriptSegment(start=float(i), end=float(i + 10), text=f"Segmento {i}.")
        for i in range(0, 120, 10)
    ]
    segments[1].text = "Por que isso acontece?"
    words = [
        WordTimestamp(start=float(i) + j * 0.5, end=float(i) + j * 0.5 + 0.4, text="palavra")
        for i in range(0, 120, 10)
        for j in range(5)
    ]
    words_path = tdir / "transcript.words.json"
    segments_path = tdir / "transcript.segments.json"
    words_path.write_text(
        json.dumps([word.model_dump(mode="json") for word in words]), encoding="utf-8"
    )
    segments_path.write_text(
        json.dumps([segment.model_dump(mode="json") for segment in segments]), encoding="utf-8"
    )
    project.transcript = Transcript(
        language="pt",
        model="small",
        duration_s=120.0,
        segments=segments,
        words=words,
        words_json_path=str(words_path),
        segments_json_path=str(segments_path),
    )
    project.artifacts.transcript_words_json = str(words_path)
    project.artifacts.transcript_segments_json = str(segments_path)
    project.status = ProjectStatus.TRANSCRIBED
    ws.save_project(project)
    return ws, project


def test_prescore_writes_artifact_and_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENCUT_PRESCORE_ENABLED", "true")
    ws, project = _make_project(tmp_path)

    result = PrescoreService(ws).score(project)

    assert result.steps["prescore"].status == "completed"
    assert result.analysis is not None
    assert result.analysis.preferred_windows
    assert all(20.0 <= window.duration <= 75.0 for window in result.analysis.preferred_windows)
    assert result.artifacts.heuristics_json
    artifact = Path(result.artifacts.heuristics_json)
    assert artifact.exists()
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    assert payload["version"] == "v1"
    assert len(payload["windows"]) == len(result.analysis.preferred_windows)


def test_prescore_disabled_keeps_full_transcript_behavior(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENCUT_PRESCORE_ENABLED", "false")
    ws, project = _make_project(tmp_path)

    result = PrescoreService(ws).score(project)

    assert result.analysis is not None
    assert result.analysis.preferred_windows == []
    assert "prescore" not in result.steps
    assert result.artifacts.heuristics_json is None


def test_prescore_cache_skips_unless_force(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENCUT_PRESCORE_ENABLED", "true")
    ws, project = _make_project(tmp_path)

    first = PrescoreService(ws).score(project)
    cached = PrescoreService(ws).score(ws.load_project(first.project_id), force=False)

    assert cached.steps["prescore"].finished_at == first.steps["prescore"].finished_at


def test_prescore_failure_falls_back_without_breaking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENCUT_PRESCORE_ENABLED", "true")
    ws, project = _make_project(tmp_path)
    import core.services.prescore_service as module

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("scorer indisponível")

    monkeypatch.setattr(module, "score_windows", _boom)

    result = PrescoreService(ws).score(project)

    assert result.analysis is not None
    assert result.analysis.preferred_windows == []
    assert result.steps["prescore"].status == "completed"
    assert "fallback" in (result.steps["prescore"].message or "")
