import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import core.services.render_service as render_service_module
from core.adapters.media.ffmpeg_renderer import RenderOutputs
from core.adapters.media.silence_detector import SilenceInterval
from core.adapters.subtitles.ass_karaoke_builder import AssBuildResult
from core.adapters.vision.face_tracker import CropKeyframe
from core.domain.candidate import ClipCandidate, SubtitleOverride
from core.domain.compilation import RenderKind
from core.domain.enums import (
    CandidateStatus,
    InputType,
    OutputFormat,
    ProjectStatus,
    RenderStatus,
    StepStatus,
)
from core.domain.project import ProjectSettings
from core.domain.render import RenderResult
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp
from core.services.render_service import RenderService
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
        "color=c=black:s=320x240:d=2",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=44100:cl=mono",
        "-t",
        "2",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr or r.stdout
    return path


def _make_project(tmp_path: Path):
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin=str(tmp_path / "in.mp4"),
        input_type=InputType.LOCAL_FILE,
        settings=ProjectSettings(min_clip_s=1.0, max_clip_s=75.0),
        title_hint="in",
    )
    video = _make_test_video(Path(project.workspace_dir) / "source" / "source.mp4")
    project.source.local_video_path = str(video)
    project.source.duration_s = 2.0
    project.status = ProjectStatus.REVIEWED

    words = [
        WordTimestamp(start=0.0, end=0.5, text="ola"),
        WordTimestamp(start=0.5, end=1.0, text="mundo"),
    ]
    segs = [TranscriptSegment(start=0.0, end=1.0, text="ola mundo", words=words)]
    project.transcript = Transcript(
        language="pt", model="small", duration_s=2.0, segments=segs, words=words
    )
    project.candidates = [
        ClipCandidate(
            id="clip_001",
            start=0.0,
            end=1.0,
            duration=1.0,
            score=90,
            title="T1",
            description="D1",
            hashtags=["#a"],
            status=CandidateStatus.APPROVED,
        ),
        ClipCandidate(
            id="clip_002",
            start=1.0,
            end=2.0,
            duration=1.0,
            score=80,
            title="T2",
            status=CandidateStatus.SUGGESTED,
        ),
    ]
    ws.save_project(project)
    return ws, project


def _make_fake_source_project(tmp_path: Path):
    """Projeto com mídia falsa para testar apenas o wiring do RenderService."""
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin=str(tmp_path / "in.mp4"),
        input_type=InputType.LOCAL_FILE,
        settings=ProjectSettings(
            min_clip_s=1.0,
            max_clip_s=5.0,
            jump_cut_enabled=True,
            auto_crop_enabled=True,
            crop_sample_fps=3.0,
            crop_smooth_window=7,
        ),
        title_hint="in",
    )
    source = Path(project.workspace_dir) / "source" / "source.mp4"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"fake media")
    project.source.local_video_path = str(source)
    project.source.duration_s = 3.0
    project.status = ProjectStatus.REVIEWED

    words = [
        WordTimestamp(start=0.0, end=0.5, text="ola"),
        WordTimestamp(start=2.0, end=2.5, text="mundo"),
    ]
    segs = [TranscriptSegment(start=0.0, end=3.0, text="ola mundo", words=words)]
    project.transcript = Transcript(
        language="pt", model="small", duration_s=3.0, segments=segs, words=words
    )
    project.candidates = [
        ClipCandidate(
            id="clip_001",
            start=0.0,
            end=3.0,
            duration=3.0,
            score=90,
            title="T1",
            status=CandidateStatus.APPROVED,
        )
    ]
    ws.save_project(project)
    return ws, project


class FakeSilenceDetector:
    def __init__(self) -> None:
        self.calls = 0

    def detect(self, *args: Any, **kwargs: Any) -> list[SilenceInterval]:
        self.calls += 1
        return [SilenceInterval(start=1.0, end=1.5, duration=0.5)]


class FailingSilenceDetector:
    def __init__(self) -> None:
        self.calls = 0

    def detect(self, *args: Any, **kwargs: Any) -> list[SilenceInterval]:
        self.calls += 1
        raise RuntimeError("ffmpeg indisponível")


class FakeFaceTracker:
    def __init__(self, keyframes: list[CropKeyframe] | None = None) -> None:
        self.keyframes = keyframes
        self.detect_calls: list[dict[str, Any]] = []

    def detect_crop_path(self, *args: Any, **kwargs: Any) -> list[CropKeyframe] | None:
        self.detect_calls.append(kwargs)
        return self.keyframes

    def save_crop_path(self, keyframes: list[CropKeyframe], path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "mode": "single_speaker",
            "keyframes": [{"t": k.t, "cx": k.cx, "cy": k.cy} for k in keyframes],
        }
        Path(path).write_text(json.dumps(payload), encoding="utf-8")


class FakeAssBuilder:
    def __init__(self) -> None:
        self.captured: dict[str, Any] = {}

    def build_for_clip(self, **kwargs: Any) -> AssBuildResult:
        self.captured = kwargs
        output = Path(kwargs["output_path"])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("[Events]\n", encoding="utf-8")
        return AssBuildResult(ass_path=str(output), line_count=1)


class FakeRenderer:
    def __init__(self) -> None:
        self.captured: dict[str, Any] = {}

    def render_clip(self, **kwargs: Any) -> RenderOutputs:
        self.captured = kwargs
        candidate_id = str(kwargs["candidate_id"])
        out_dir = Path(kwargs["output_dir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        video = out_dir / f"{candidate_id}.mp4"
        ass = Path(kwargs["ass_path"])
        srt = Path(kwargs["srt_path"])
        metadata_json = out_dir / f"{candidate_id}.metadata.json"
        metadata_txt = out_dir / f"{candidate_id}.metadata.txt"
        ffmpeg_log = out_dir / f"{candidate_id}.ffmpeg.log"
        for path in (video, ass, srt, metadata_json, metadata_txt, ffmpeg_log):
            path.write_text("fake", encoding="utf-8")
        return RenderOutputs(
            video_path=video,
            ass_path=ass,
            srt_path=srt,
            metadata_json_path=metadata_json,
            metadata_txt_path=metadata_txt,
            thumbnail_path=None,
            ffmpeg_log_path=ffmpeg_log,
            jump_cut_applied=bool(kwargs.get("kept_segments")),
            auto_crop_applied=bool(kwargs.get("crop_keyframes")),
        )


def test_render_approved_candidate_exports_files(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    svc = RenderService(ws)

    project = svc.render(project, candidate_id="clip_001", output_format=OutputFormat.VERTICAL_9_16)

    assert project.status == ProjectStatus.RENDERED
    rr = next(r for r in project.renders if r.candidate_id == "clip_001")
    assert rr.status == RenderStatus.DONE
    assert rr.video_path and Path(rr.video_path).exists()
    assert rr.ass_path and Path(rr.ass_path).exists()
    assert rr.srt_path and Path(rr.srt_path).exists()
    assert rr.metadata_json_path and Path(rr.metadata_json_path).exists()
    assert rr.metadata_txt_path and Path(rr.metadata_txt_path).exists()

    c = next(c for c in project.candidates if c.id == "clip_001")
    assert c.status == CandidateStatus.RENDERED

    # should not render suggested candidate
    assert not any(r.candidate_id == "clip_002" for r in project.renders)


def test_render_requires_approved(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="x", input_type=InputType.LOCAL_FILE, settings=ProjectSettings()
    )
    project.candidates = [
        ClipCandidate(id="clip_001", start=0, end=1, duration=1, status=CandidateStatus.SUGGESTED)
    ]
    project.source.local_video_path = str(tmp_path / "missing.mp4")
    project.transcript = Transcript(language="pt", segments=[], words=[])
    ws.save_project(project)

    svc = RenderService(ws)
    with pytest.raises(RuntimeError, match="aprovado"):
        svc.render(project)


def test_render_wires_detections_into_subtitles_and_renderer(tmp_path: Path, monkeypatch) -> None:
    ws, project = _make_fake_source_project(tmp_path)
    detector = FakeSilenceDetector()
    tracker = FakeFaceTracker(
        [CropKeyframe(t=0.0, cx=0.3, cy=0.5), CropKeyframe(t=2.0, cx=0.7, cy=0.5)]
    )
    ass_builder = FakeAssBuilder()
    renderer = FakeRenderer()
    monkeypatch.setattr(render_service_module, "SilenceDetector", lambda: detector)
    monkeypatch.setattr(render_service_module, "FaceTracker", lambda: tracker)
    monkeypatch.setattr(render_service_module, "AssKaraokeBuilder", lambda: ass_builder)
    monkeypatch.setattr(render_service_module, "FFmpegRenderer", lambda: renderer)
    candidate = project.candidates[0]
    candidate.crop_x = 0.65
    candidate.crop_vertical_bias = 0.12
    candidate.subtitle_overrides = [SubtitleOverride(source_start=0.0, text="legenda editada")]

    project = RenderService(ws).render(
        project,
        candidate_id="clip_001",
        output_format=OutputFormat.VERTICAL_9_16,
    )

    assert detector.calls == 1
    assert tracker.detect_calls[0]["sample_fps"] == 3.0
    assert tracker.detect_calls[0]["smooth_window"] == 7
    assert ass_builder.captured["kept_segments"] and len(ass_builder.captured["kept_segments"]) == 2
    assert renderer.captured["kept_segments"] and len(renderer.captured["kept_segments"]) == 2
    assert renderer.captured["crop_keyframes"] and len(renderer.captured["crop_keyframes"]) == 2
    assert renderer.captured["auto_crop_enabled"] is True
    assert renderer.captured["crop_x_override"] == 0.65
    assert renderer.captured["crop_vertical_bias"] == 0.12
    assert renderer.captured["zoom_pulses"]
    assert ass_builder.captured["subtitle_overrides"][0].text == "legenda editada"

    result = next(r for r in project.renders if r.candidate_id == "clip_001")
    assert result.status == RenderStatus.DONE
    assert result.jump_cut_applied is True
    assert result.auto_crop_applied is True

    analysis = Path(project.workspace_dir) / "analysis"
    assert (analysis / "clip_001.silences.json").exists()
    assert (analysis / "clip_001.crop_path.json").exists()
    assert project.steps["edit:clip_001"].status == StepStatus.COMPLETED
    assert project.artifacts.silences_json and Path(project.artifacts.silences_json).exists()
    assert project.artifacts.crop_path_json and Path(project.artifacts.crop_path_json).exists()

    # Segunda chamada usa cache: nenhuma detecção é repetida.
    RenderService(ws).render(
        project, candidate_id="clip_001", output_format=OutputFormat.VERTICAL_9_16
    )
    assert detector.calls == 1


def test_render_falls_back_when_detection_fails(tmp_path: Path, monkeypatch) -> None:
    ws, project = _make_fake_source_project(tmp_path)
    detector = FailingSilenceDetector()
    tracker = FakeFaceTracker(keyframes=None)
    renderer = FakeRenderer()
    monkeypatch.setattr(render_service_module, "SilenceDetector", lambda: detector)
    monkeypatch.setattr(render_service_module, "FaceTracker", lambda: tracker)
    monkeypatch.setattr(render_service_module, "AssKaraokeBuilder", lambda: FakeAssBuilder())
    monkeypatch.setattr(render_service_module, "FFmpegRenderer", lambda: renderer)

    project = RenderService(ws).render(
        project,
        candidate_id="clip_001",
        output_format=OutputFormat.VERTICAL_9_16,
    )

    result = next(r for r in project.renders if r.candidate_id == "clip_001")
    assert result.status == RenderStatus.DONE
    assert result.jump_cut_applied is False
    assert result.auto_crop_applied is False
    assert renderer.captured["kept_segments"] is None
    assert renderer.captured["crop_keyframes"] is None

    edit_step = project.steps["edit:clip_001"]
    assert edit_step.status == StepStatus.COMPLETED
    assert edit_step.message and "jump cut desativado" in edit_step.message
    assert "nenhum rosto detectado" in edit_step.message


def test_render_builds_compilation_for_two_approved_candidates(tmp_path: Path, monkeypatch) -> None:
    ws, project = _make_fake_source_project(tmp_path)
    project.candidates.append(
        ClipCandidate(
            id="clip_002",
            start=0.0,
            end=3.0,
            duration=3.0,
            score=80,
            hook_score=60,
            title="T2",
            status=CandidateStatus.APPROVED,
        )
    )
    ws.save_project(project)

    renderer = FakeRenderer()
    monkeypatch.setattr(render_service_module, "SilenceDetector", lambda: FakeSilenceDetector())
    monkeypatch.setattr(render_service_module, "FaceTracker", lambda: FakeFaceTracker([]))
    monkeypatch.setattr(render_service_module, "AssKaraokeBuilder", lambda: FakeAssBuilder())
    monkeypatch.setattr(render_service_module, "FFmpegRenderer", lambda: renderer)

    calls: list[dict[str, object]] = []

    class FakeCompilationRenderService:
        def __init__(self, service_ws: WorkspaceService) -> None:
            self.ws = service_ws

        def render(self, **kwargs: object) -> object:
            calls.append(kwargs)
            out_dir = Path(project.workspace_dir) / "renders" / "9x16"
            out_dir.mkdir(parents=True, exist_ok=True)
            video = out_dir / "compilation.mp4"
            video.write_text("fake", encoding="utf-8")
            order = list(kwargs["order"] or [])
            project.compilation_order = order
            project.renders.append(
                RenderResult(
                    candidate_id="compilation",
                    format=OutputFormat.VERTICAL_9_16,
                    render_kind=RenderKind.COMPILATION,
                    status=RenderStatus.DONE,
                    candidate_ids=order,
                    order=order,
                    video_path=str(video),
                )
            )
            self.ws.save_project(project)
            return SimpleNamespace(artifacts={"video": str(video)}, warning=None)

    monkeypatch.setattr(
        render_service_module, "CompilationRenderService", FakeCompilationRenderService
    )

    project = RenderService(ws).render(
        project, output_format=OutputFormat.VERTICAL_9_16, order=["clip_002", "clip_001"]
    )

    assert len(calls) == 1
    assert calls[0]["order"] == ["clip_002", "clip_001"]
    compilation = next(r for r in project.renders if r.render_kind == RenderKind.COMPILATION)
    assert compilation.status == RenderStatus.DONE
    assert compilation.order == ["clip_002", "clip_001"]
    assert project.compilation_order == ["clip_002", "clip_001"]
