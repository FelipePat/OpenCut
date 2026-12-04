import json
from pathlib import Path

import pytest

from core.domain.enums import InputType, ProjectStatus
from core.domain.project import ProjectSettings
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp
from core.services.transcribe_service import TranscribeService
from core.services.workspace_service import WorkspaceService


class FakeTranscriber:
    def __init__(self, should_fail: bool = False):
        self.should_fail = should_fail
        self.calls = 0

    def transcribe(self, project):
        self.calls += 1
        if self.should_fail:
            raise RuntimeError("boom")
        ws = Path(project.workspace_dir)
        tdir = ws / "transcripts"
        tdir.mkdir(parents=True, exist_ok=True)
        words = [
            WordTimestamp(start=0.0, end=0.5, text="olá"),
            WordTimestamp(start=0.5, end=1.0, text="mundo"),
        ]
        segs = [TranscriptSegment(start=0.0, end=1.0, text="olá mundo", words=words)]
        words_path = tdir / "transcript.words.json"
        segs_path = tdir / "transcript.segments.json"
        srt_path = tdir / "transcript.srt"
        words_path.write_text(
            json.dumps([w.model_dump(mode="json") for w in words]), encoding="utf-8"
        )
        segs_path.write_text(
            json.dumps([s.model_dump(mode="json") for s in segs]), encoding="utf-8"
        )
        srt_path.write_text("1\n00:00:00,000 --> 00:00:01,000\nolá mundo\n", encoding="utf-8")
        project.transcript = Transcript(
            language="pt",
            model="small",
            duration_s=1.0,
            segments=segs,
            words=words,
            words_json_path=str(words_path),
            segments_json_path=str(segs_path),
            srt_path=str(srt_path),
        )
        project.artifacts.transcript_words_json = str(words_path)
        project.artifacts.transcript_segments_json = str(segs_path)
        project.artifacts.transcript_srt = str(srt_path)
        project.status = ProjectStatus.TRANSCRIBED
        return project


def _make_ingested_project(tmp_path: Path):
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin=str(tmp_path / "input.mp4"),
        input_type=InputType.LOCAL_FILE,
        settings=ProjectSettings(),
        title_hint="input",
    )
    # simulate ingested media
    source_dir = Path(project.workspace_dir) / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    media = source_dir / "source.mp4"
    media.write_bytes(b"fake-media")
    project.source.local_video_path = str(media)
    project.status = ProjectStatus.INGESTED
    ws.save_project(project)
    return ws, project


def test_transcribe_updates_project_and_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, project = _make_ingested_project(tmp_path)
    fake = FakeTranscriber()

    import core.services.transcribe_service as mod

    monkeypatch.setattr(mod, "FasterWhisperTranscriber", lambda: fake)

    svc = TranscribeService(ws)
    project = svc.transcribe(project)

    assert project.status == ProjectStatus.TRANSCRIBED
    assert project.transcript is not None
    assert project.transcript.language == "pt"
    assert len(project.transcript.words) == 2
    assert Path(project.artifacts.transcript_words_json).exists()
    assert Path(project.artifacts.transcript_segments_json).exists()
    assert Path(project.artifacts.transcript_srt).exists()
    assert project.steps["transcribe"].status == "completed"


def test_transcribe_cache_skips_unless_force(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, project = _make_ingested_project(tmp_path)
    fake = FakeTranscriber()
    import core.services.transcribe_service as mod

    monkeypatch.setattr(mod, "FasterWhisperTranscriber", lambda: fake)

    svc = TranscribeService(ws)
    p1 = svc.transcribe(project)
    assert fake.calls == 1
    p2 = svc.transcribe(ws.load_project(p1.project_id), force=False)
    assert fake.calls == 1
    assert p2.steps["transcribe"].finished_at == p1.steps["transcribe"].finished_at
    p3 = svc.transcribe(ws.load_project(p1.project_id), force=True)
    assert fake.calls == 2
    assert p3.steps["transcribe"].finished_at != p1.steps["transcribe"].finished_at


def test_transcribe_requires_ingest(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(),
    )
    svc = TranscribeService(ws)
    with pytest.raises(RuntimeError, match="ingestão"):
        svc.transcribe(project)


def test_transcribe_rejects_media_without_speech(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, project = _make_ingested_project(tmp_path)

    class EmptyTranscriber:
        def transcribe(self, project):
            project.transcript = Transcript(
                language="en",
                model="small",
                duration_s=10.0,
                segments=[],
                words=[],
            )
            project.status = ProjectStatus.TRANSCRIBED
            return project

    import core.services.transcribe_service as mod

    monkeypatch.setattr(mod, "FasterWhisperTranscriber", lambda: EmptyTranscriber())

    with pytest.raises(RuntimeError, match="Nenhuma fala"):
        TranscribeService(ws).transcribe(project)
