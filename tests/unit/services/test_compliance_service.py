import json
from pathlib import Path

from core.adapters.media.ffprobe import MediaMetadata
from core.domain.compliance import ComplianceStatus, LoudnessMetrics
from core.domain.enums import InputType, RenderStatus
from core.domain.project import ProjectSettings
from core.domain.render import RenderResult
from core.services.compliance_service import ComplianceService
from core.services.workspace_service import WorkspaceService


def _status(value) -> str:
    return str(getattr(value, "value", value))


def _make_project(tmp_path: Path):
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(),
    )
    video = Path(project.workspace_dir) / "renders" / "9x16" / "clip_001.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"fake video")
    project.renders.append(
        RenderResult(
            candidate_id="clip_001",
            status=RenderStatus.DONE,
            video_path=str(video),
        )
    )
    ws.save_project(project)
    return ws, project


def _meta(**overrides) -> MediaMetadata:
    data = {
        "duration_s": 30.0,
        "width": 1080,
        "height": 1920,
        "fps": 30.0,
        "audio_codec": "aac",
    }
    data.update(overrides)
    return MediaMetadata(**data)


def _clean_loudness() -> LoudnessMetrics:
    return LoudnessMetrics(integrated_lufs=-14.0, true_peak_dbtp=-1.5, lra_lu=8.0)


def test_compliance_cleared_and_artifact(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: _meta(),
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.CLEARED.value
    assert project.steps["compliance"].status == "completed"
    assert project.artifacts.compliance_json
    payload = json.loads(Path(project.artifacts.compliance_json).read_text(encoding="utf-8"))
    assert payload["targets"][0]["target"] == "clip:clip_001"


def test_compliance_needs_review_for_loudness_out_of_range(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: _meta(),
        loudness_probe=lambda *args, **kwargs: LoudnessMetrics(
            integrated_lufs=-20.0, true_peak_dbtp=-2.0, lra_lu=8.0
        ),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.NEEDS_REVIEW.value


def test_compliance_blocks_clipping(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: _meta(),
        loudness_probe=lambda *args, **kwargs: LoudnessMetrics(
            integrated_lufs=-14.0, true_peak_dbtp=0.5, lra_lu=8.0
        ),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.BLOCKED.value


def test_compliance_blocks_without_audio(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: _meta(audio_codec=None),
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.BLOCKED.value


def test_compliance_degrades_when_ffprobe_missing(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: (_ for _ in ()).throw(FileNotFoundError("ffprobe")),
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.NEEDS_REVIEW.value


def test_compliance_blocks_corrupt_media(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: (_ for _ in ()).throw(RuntimeError("corrompido")),
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.BLOCKED.value


def test_compliance_without_targets_needs_review(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(),
    )
    service = ComplianceService(
        ws,
        probe=lambda path: _meta(),
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.NEEDS_REVIEW.value
    assert report.targets[0].target == "none"


def test_compliance_flags_long_black_end_card(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: _meta(),
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [(28.0, 30.5)],
        silence_probe=lambda *args, **kwargs: [],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.NEEDS_REVIEW.value


def test_compliance_caches_result(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    calls = {"probe": 0}

    def probe(path: Path) -> MediaMetadata:
        calls["probe"] += 1
        return _meta()

    service = ComplianceService(
        ws,
        probe=probe,
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [],
    )

    first = service.evaluate(project)
    second = service.evaluate(project)

    assert calls["probe"] == 1
    assert first.checked_at == second.checked_at


def test_compliance_flags_start_silence_hole(tmp_path: Path) -> None:
    # Issue #2: buraco de silêncio de 2,26s no início não pode passar no QC.
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: _meta(),
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: [(0.744469, 3.002604)],
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.NEEDS_REVIEW.value
    check = next(c for c in report.targets[0].checks if c.name == "start_silence")
    assert _status(check.status) == ComplianceStatus.NEEDS_REVIEW.value
    assert check.value == "2.26s"


def test_compliance_start_silence_unavailable_needs_review(tmp_path: Path) -> None:
    ws, project = _make_project(tmp_path)
    service = ComplianceService(
        ws,
        probe=lambda path: _meta(),
        loudness_probe=lambda *args, **kwargs: _clean_loudness(),
        black_probe=lambda *args, **kwargs: [],
        silence_probe=lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    report = service.evaluate(project)

    assert _status(report.status) == ComplianceStatus.NEEDS_REVIEW.value
    check = next(c for c in report.targets[0].checks if c.name == "start_silence")
    assert _status(check.status) == ComplianceStatus.NEEDS_REVIEW.value
