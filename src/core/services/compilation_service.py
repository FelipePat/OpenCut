from __future__ import annotations

import json
from pathlib import Path

from core.domain.candidate import ClipCandidate
from core.domain.compilation import (
    CompilationChapter,
    CompilationClip,
    CompilationPlan,
    CompilationTransition,
    CropPoint,
    EditPlanLike,
    KeptInterval,
)
from core.domain.enums import CandidateStatus, OutputFormat
from core.domain.project import Project
from core.utils.paths import ensure_dir
from core.utils.time_remap import timeline_duration


class CompilationService:
    """Builds the long-form timeline from the candidates approved in review."""

    @staticmethod
    def approved_candidates(
        project: Project, order: list[str] | None = None
    ) -> list[ClipCandidate]:
        by_id = {
            candidate.id: candidate
            for candidate in project.candidates
            if candidate.status in {CandidateStatus.APPROVED, CandidateStatus.RENDERED}
        }
        if order is None:
            return list(by_id.values())
        selected: list[ClipCandidate] = []
        for candidate_id in order:
            candidate = by_id.get(candidate_id)
            if candidate is None:
                raise ValueError(f"Candidato {candidate_id} não está aprovado para a compilação.")
            selected.append(candidate)
        return selected

    @staticmethod
    def order_for_retention(
        candidates: list[ClipCandidate],
        strategy: str = "retention",
        manual_order: list[str] | None = None,
    ) -> list[str]:
        if not candidates:
            return []
        ids = [candidate.id for candidate in candidates]
        if len(ids) == 1:
            return ids

        if manual_order:
            known = set(ids)
            ordered = [cid for cid in manual_order if cid in known]
            seen_ordered = set(ordered)
            ordered.extend(cid for cid in ids if cid not in seen_ordered)
            return ordered

        if strategy == "source_order":
            return [c.id for c in sorted(candidates, key=lambda c: (c.start, c.end))]
        if strategy == "score":
            return [c.id for c in sorted(candidates, key=lambda c: (-c.score, c.start, c.end))]
        if strategy != "retention":
            raise ValueError(f"Estratégia de compilação desconhecida: {strategy}")

        # Strongest opening hook.
        remaining = list(candidates)
        first = max(
            remaining,
            key=lambda c: (c.hook_score, c.score, -c.start),
        )
        remaining.remove(first)

        # Climax goes to the middle; closing goes to the end.
        climax = max(remaining, key=lambda c: (c.score, c.retention_score, -c.start))
        remaining.remove(climax)
        closing = (
            max(remaining, key=lambda c: (c.score, c.hook_score, -c.start)) if remaining else None
        )
        if closing is not None:
            remaining.remove(closing)

        remaining.sort(key=lambda c: (-c.score, c.start, c.end))

        order = [first.id]
        left: list[str] = []
        right: list[str] = []
        for index, candidate in enumerate(remaining):
            (left if index % 2 == 0 else right).append(candidate.id)
        order.extend(reversed(left))
        order.append(climax.id)
        order.extend(right)
        if closing is not None:
            order.append(closing.id)

        # Defensive: preserve every approved candidate exactly once.
        result: list[str] = []
        seen: set[str] = set()
        for cid in order:
            if cid in seen:
                continue
            seen.add(cid)
            result.append(cid)
        for cid in ids:
            if cid not in seen:
                result.append(cid)
        return result

    def build_plan(
        self,
        project: Project,
        candidates: list[ClipCandidate],
        edits: dict[str, EditPlanLike],
        video_paths: dict[str, Path],
        output_format: OutputFormat,
        transition: CompilationTransition,
        transition_s: float,
        strategy: str = "retention",
        manual_order: list[str] | None = None,
    ) -> CompilationPlan:
        order = self.order_for_retention(candidates, strategy, manual_order)
        by_id = {candidate.id: candidate for candidate in candidates}

        clips: list[CompilationClip] = []
        chapters: list[CompilationChapter] = []
        offset = 0.0
        for index, candidate_id in enumerate(order):
            candidate = by_id[candidate_id]
            edit = edits.get(candidate_id)
            kept_segments = [
                KeptInterval(
                    src_start=segment.src_start,
                    src_end=segment.src_end,
                    dst_start=segment.dst_start,
                    dst_end=segment.dst_end,
                )
                for segment in (getattr(edit, "kept_segments", None) or [])
            ]
            crop_keyframes = [
                CropPoint(t=keyframe.t, cx=keyframe.cx, cy=keyframe.cy)
                for keyframe in (getattr(edit, "crop_keyframes", None) or [])
            ]
            clip_duration = max(
                0.1,
                timeline_duration(kept_segments, candidate.end - candidate.start),
            )
            video_path = video_paths.get(candidate_id)
            if video_path is None or not video_path.exists():
                raise ValueError(f"Candidato {candidate_id} ainda não possui vídeo renderizado.")
            clips.append(
                CompilationClip(
                    candidate_id=candidate_id,
                    video_path=video_path,
                    source_start=candidate.start,
                    source_end=candidate.end,
                    kept_segments=kept_segments,
                    crop_keyframes=crop_keyframes,
                    offset_s=offset,
                    duration_s=clip_duration,
                    title=candidate.title or candidate_id,
                )
            )
            chapters.append(
                CompilationChapter(time_s=offset, title=candidate.title or candidate_id)
            )
            offset += clip_duration
            if transition == CompilationTransition.FADE and index < len(order) - 1:
                offset -= transition_s
            offset = max(0.05, offset)

        total_duration = max(0.05, offset)
        return CompilationPlan(
            format=output_format,
            strategy=strategy,
            transition=transition,
            transition_s=transition_s,
            order=order,
            clips=clips,
            total_duration_s=total_duration,
            chapters=chapters,
        )

    @staticmethod
    def save_plan(plan: CompilationPlan, path: Path) -> str:
        ensure_dir(path.parent)
        path.write_text(
            json.dumps(plan.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return str(path)
