from pathlib import Path

from core.domain.candidate import ClipCandidate
from core.domain.compilation import CompilationTransition, KeptInterval
from core.domain.enums import CandidateStatus, InputType, OutputFormat
from core.domain.project import Project, SourceAsset
from core.services.compilation_service import CompilationService


def _candidate(cid: str, score: float, hook: float, retention: float) -> ClipCandidate:
    return ClipCandidate(
        id=cid,
        start=0,
        end=10,
        duration=10,
        score=score,
        hook_score=hook,
        retention_score=retention,
        status=CandidateStatus.APPROVED,
        title=cid,
    )


def test_order_for_retention_puts_hook_first_climax_middle_and_closing_last() -> None:
    candidates = [
        _candidate("a", 70, 20, 70),
        _candidate("b", 95, 40, 95),
        _candidate("c", 60, 10, 60),
        _candidate("d", 85, 95, 80),
    ]

    order = CompilationService.order_for_retention(candidates)

    assert order == ["d", "c", "b", "a"]


def test_manual_order_is_preserved_and_missing_ids_are_appended() -> None:
    candidates = [_candidate("a", 70, 20, 70), _candidate("b", 95, 40, 95)]

    order = CompilationService.order_for_retention(candidates, manual_order=["b", "a"])

    assert order == ["b", "a"]


def test_build_plan_uses_rendered_paths_and_applies_fade_overlap(tmp_path: Path) -> None:
    videos = {}
    for cid in ("a", "b"):
        path = tmp_path / f"{cid}.mp4"
        path.write_bytes(b"video")
        videos[cid] = path

    project = Project(
        project_id="p",
        workspace_dir=str(tmp_path),
        source=SourceAsset(input_type=InputType.LOCAL_FILE, origin="x"),
    )
    candidates = [_candidate("a", 70, 90, 70), _candidate("b", 95, 40, 95)]

    class Edit:
        kept_segments = [KeptInterval(src_start=0, src_end=8, dst_start=0, dst_end=8)]
        crop_keyframes = []

    plan = CompilationService().build_plan(
        project=project,
        candidates=candidates,
        edits={"a": Edit(), "b": Edit()},
        video_paths=videos,
        output_format=OutputFormat.HORIZONTAL_16_9,
        transition=CompilationTransition.FADE,
        transition_s=0.5,
        manual_order=["a", "b"],
    )

    assert plan.order == ["a", "b"]
    assert plan.clips[0].offset_s == 0.0
    assert plan.clips[1].offset_s == 7.5
    assert plan.total_duration_s == 15.5
    assert [chapter.time_s for chapter in plan.chapters] == [0.0, 7.5]
