from pathlib import Path

from core.domain.candidate import ClipCandidate
from core.domain.enums import CandidateStatus, InputType
from core.domain.project import Project, ProjectSettings
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp
from core.services.rights_service import RightsService
from core.services.workspace_service import WorkspaceService


def _make_project(ws: WorkspaceService, license_value: str = "own") -> Project:
    return ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(rights_license=license_value, rights_auto_credit=False),
    )


def _approved_candidate(start: float, end: float, description: str = "") -> ClipCandidate:
    return ClipCandidate(
        id="clip_001",
        start=start,
        end=end,
        duration=end - start,
        status=CandidateStatus.APPROVED,
        description=description,
    )


def test_analyze_without_transcript_does_not_raise(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = _make_project(ws)
    project.candidates = [_approved_candidate(0.0, 10.0, description="sem link")]

    report = RightsService(ws).analyze(project)

    assert report.project_id == project.project_id
    assert not any(f.reason == "Trecho com possível material de terceiros" for f in report.flags)
    assert project.artifacts.rights_report_json
    assert Path(project.artifacts.rights_report_json).exists()
    assert project.steps["rights"].status == "completed"


def test_analyze_flags_risk_terms_inside_candidate(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = _make_project(ws)
    project.transcript = Transcript(
        language="pt",
        segments=[
            TranscriptSegment(
                start=0.0,
                end=10.0,
                text="isso tem copyright de terceiros",
                words=[
                    WordTimestamp(start=1.0, end=2.0, text="copyright"),
                    WordTimestamp(start=2.0, end=3.0, text="terceiros"),
                ],
            )
        ],
    )
    project.candidates = [_approved_candidate(0.0, 10.0)]

    report = RightsService(ws).analyze(project)

    risk = [f for f in report.flags if f.reason == "Trecho com possível material de terceiros"]
    assert len(risk) == 1
    assert risk[0].candidate_id == "clip_001"
    assert risk[0].evidence == "copyright"
