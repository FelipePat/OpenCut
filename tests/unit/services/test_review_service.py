from pathlib import Path

import pytest

from core.domain.candidate import ClipCandidate, SubtitleOverride
from core.domain.enums import CandidateStatus, InputType, ProjectStatus
from core.domain.project import ProjectSettings
from core.services.review_service import ReviewService
from core.services.workspace_service import WorkspaceService


def _make_project_with_candidates(tmp_path: Path):
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(min_clip_s=20.0, max_clip_s=75.0),
    )
    project.source.duration_s = 300.0
    project.status = ProjectStatus.ANALYZED
    project.candidates = [
        ClipCandidate(
            id="clip_001",
            start=10.0,
            end=40.0,
            duration=30.0,
            score=90,
            title="A",
            hook_text="hook A",
        ),
        ClipCandidate(
            id="clip_002",
            start=50.0,
            end=80.0,
            duration=30.0,
            score=80,
            title="B",
            hook_text="hook B",
        ),
    ]
    ws.save_project(project)
    return ws, project


def test_approve_reject_and_persist(tmp_path: Path) -> None:
    ws, project = _make_project_with_candidates(tmp_path)
    svc = ReviewService(ws)

    svc.approve(project, "clip_001")
    p = ws.load_project(project.project_id)
    assert p.candidates[0].status == CandidateStatus.APPROVED
    assert p.status == ProjectStatus.REVIEWED

    svc.reject(p, "clip_002")
    p2 = ws.load_project(project.project_id)
    assert p2.candidates[1].status == CandidateStatus.REJECTED


def test_update_candidate_times_and_metadata(tmp_path: Path) -> None:
    ws, project = _make_project_with_candidates(tmp_path)
    svc = ReviewService(ws)

    svc.update_candidate(
        project,
        "clip_001",
        start=12.0,
        end=45.0,
        title="Novo título",
        description="desc",
        hook_text="novo hook",
        hashtags=["#a", "b"],
    )
    p = ws.load_project(project.project_id)
    c = p.candidates[0]
    assert c.start == 12.0
    assert c.end == 45.0
    assert c.duration == 33.0
    assert c.title == "Novo título"
    assert c.description == "desc"
    assert c.hook_text == "novo hook"
    assert c.hashtags == ["#a", "b"]


def test_update_candidate_syncs_headline_crop_and_subtitles(tmp_path: Path) -> None:
    ws, project = _make_project_with_candidates(tmp_path)
    project.candidates[0].editorial_headline = "A"
    svc = ReviewService(ws)

    svc.update_candidate(
        project,
        "clip_001",
        title="Título corrigido",
        crop_x=0.7,
        crop_vertical_bias=0.2,
        subtitle_overrides=[SubtitleOverride(source_start=1.234, text="  texto  corrigido ")],
    )

    candidate = ws.load_project(project.project_id).candidates[0]
    assert candidate.title == "Título corrigido"
    assert candidate.editorial_headline == "Título corrigido"
    assert candidate.crop_x == 0.7
    assert candidate.crop_vertical_bias == 0.2
    assert len(candidate.subtitle_overrides) == 1
    assert candidate.subtitle_overrides[0].source_start == 1.23
    assert candidate.subtitle_overrides[0].text == "texto corrigido"

    svc.update_candidate(project, "clip_001", editorial_headline="Headline própria", crop_x=None)
    candidate = ws.load_project(project.project_id).candidates[0]
    assert candidate.editorial_headline == "Headline própria"
    assert candidate.crop_x is None


def test_update_rejects_invalid_times(tmp_path: Path) -> None:
    ws, project = _make_project_with_candidates(tmp_path)
    svc = ReviewService(ws)

    with pytest.raises(ValueError):
        svc.update_candidate(project, "clip_001", start=50.0, end=40.0)
    with pytest.raises(ValueError):
        svc.update_candidate(project, "clip_001", start=0.0, end=5.0)  # too short


def test_generate_edit_plans_for_approved(tmp_path: Path) -> None:
    ws, project = _make_project_with_candidates(tmp_path)
    svc = ReviewService(ws)
    svc.approve(project, "clip_001")
    project = ws.load_project(project.project_id)

    plans = svc.generate_edit_plans(project)
    assert len(plans) == 1
    assert plans[0].name == "clip_001.plan.json"
    content = plans[0].read_text(encoding="utf-8")
    assert '"candidate_id": "clip_001"' in content
    assert (Path(project.workspace_dir) / "edits" / "clip_001.plan.json").exists()


def test_mark_reviewed(tmp_path: Path) -> None:
    ws, project = _make_project_with_candidates(tmp_path)
    svc = ReviewService(ws)
    svc.mark_reviewed(project)
    p = ws.load_project(project.project_id)
    assert p.status == ProjectStatus.REVIEWED
