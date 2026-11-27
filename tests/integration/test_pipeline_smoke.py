"""Smoke test ponta a ponta com mídia sintética e adaptadores de IA falsos."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

import core.services.curate_service as curate_service_module
import core.services.transcribe_service as transcribe_service_module
from core.domain.curation import CuratedCandidate, CurationResponse
from core.domain.enums import InputType, ProjectStatus, RenderStatus
from core.domain.project import AnalysisResult, ProjectSettings
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp
from core.services.curate_service import CurateService
from core.services.ingest_service import IngestService
from core.services.render_service import RenderService
from core.services.review_service import ReviewService
from core.services.transcribe_service import TranscribeService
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
    pytest.skip("ffmpeg não disponível")


def _make_video(path: Path) -> Path:
    ffmpeg = _ffmpeg()
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=320x240:d=4",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=4",
        "-t",
        "4",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr or result.stdout
    return path


class FakeTranscriber:
    def __init__(self) -> None:
        self.calls = 0

    def transcribe(self, project: Any) -> Any:
        self.calls += 1
        words = [
            WordTimestamp(start=0.0, end=0.8, text="ola"),
            WordTimestamp(start=0.8, end=1.6, text="mundo"),
            WordTimestamp(start=2.0, end=2.8, text="teste"),
            WordTimestamp(start=2.8, end=3.6, text="final"),
        ]
        segments = [
            TranscriptSegment(start=0.0, end=2.0, text="ola mundo", words=words[:2]),
            TranscriptSegment(start=2.0, end=4.0, text="teste final", words=words[2:]),
        ]
        project.transcript = Transcript(
            language="pt",
            model="fake-whisper",
            duration_s=4.0,
            segments=segments,
            words=words,
        )

        transcripts_dir = Path(project.workspace_dir) / "transcripts"
        transcripts_dir.mkdir(parents=True, exist_ok=True)
        words_path = transcripts_dir / "words.json"
        segments_path = transcripts_dir / "segments.json"
        srt_path = transcripts_dir / "transcript.srt"
        words_path.write_text(json.dumps([w.model_dump() for w in words]), encoding="utf-8")
        segments_path.write_text(json.dumps([s.model_dump() for s in segments]), encoding="utf-8")
        srt_path.write_text("1\n00:00:00,000 --> 00:00:01,000\nola mundo\n", encoding="utf-8")
        project.artifacts.transcript_words_json = str(words_path)
        project.artifacts.transcript_segments_json = str(segments_path)
        project.artifacts.transcript_srt = str(srt_path)
        project.transcript.words_json_path = str(words_path)
        project.transcript.segments_json_path = str(segments_path)
        project.transcript.srt_path = str(srt_path)
        return project


class FakeCurator:
    def __init__(self) -> None:
        self.calls = 0

    def curate(self, project: Any) -> tuple[Any, CurationResponse]:
        self.calls += 1
        response = CurationResponse(
            video_summary="Vídeo sintético de teste",
            language="pt",
            candidates=[
                CuratedCandidate(
                    start_s=1.0,
                    end_s=3.0,
                    hook="gancho",
                    climax="clímax",
                    closing="fechamento",
                    viral_score=88,
                    retention_score=80,
                    hook_strength=85,
                    title="Corte viral",
                    description="Descrição do corte",
                    hashtags=["#teste"],
                )
            ],
        )
        path = Path(project.workspace_dir) / "analysis" / "gemini_response.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(response.model_dump_json(), encoding="utf-8")
        project.artifacts.gemini_response_json = str(path)
        return project, response


def test_pipeline_smoke_ingest_transcribe_curate_review_render(tmp_path: Path, monkeypatch) -> None:
    video = _make_video(tmp_path / "input.mp4")
    ws = WorkspaceService(tmp_path / "workspaces")
    settings = ProjectSettings(
        min_clip_s=1.0,
        max_clip_s=4.0,
        max_candidates=2,
        auto_crop_enabled=False,
        jump_cut_enabled=True,
        subtitle_words_per_line=2,
    )
    project = ws.create_project(
        origin=str(video),
        input_type=InputType.LOCAL_FILE,
        settings=settings,
        title_hint="input",
    )

    project = IngestService(ws).ingest(project)
    assert project.source.local_video_path and Path(project.source.local_video_path).exists()

    transcriber = FakeTranscriber()
    curator = FakeCurator()
    monkeypatch.setattr(transcribe_service_module, "FasterWhisperTranscriber", lambda: transcriber)
    monkeypatch.setattr(curate_service_module, "GeminiCurator", lambda: curator)

    project = TranscribeService(ws).transcribe(project)
    assert project.status == ProjectStatus.TRANSCRIBED
    assert transcriber.calls == 1

    project.analysis = AnalysisResult()
    project = CurateService(ws).analyze(project)
    assert project.status == ProjectStatus.ANALYZED
    assert curator.calls == 1
    assert len(project.candidates) == 1

    review = ReviewService(ws)
    candidate = project.candidates[0]
    review.approve(project, candidate.id)
    project = review.mark_reviewed(project)

    project = RenderService(ws).render(
        project,
        candidate_id=candidate.id,
        output_format=settings.default_format,
    )

    assert project.status == ProjectStatus.RENDERED
    render = next(r for r in project.renders if r.candidate_id == candidate.id)
    assert render.status == RenderStatus.DONE
    assert render.video_path and Path(render.video_path).exists()
    assert render.srt_path and Path(render.srt_path).exists()
    assert render.ass_path and Path(render.ass_path).exists()
    assert render.auto_crop_applied is False
    assert Path(project.workspace_dir, "analysis", f"{candidate.id}.silences.json").exists()
