import json
import logging
import re
from pathlib import Path

from core.adapters.ai.gemini_curator import GeminiCurator
from core.adapters.ai.llm import LLMError
from core.adapters.vision.peak_frame import PeakFrameDetector
from core.config import get_settings
from core.domain.candidate import ClipCandidate
from core.domain.curation import CuratedCandidate, CurationResponse
from core.domain.enums import CandidateStatus, ProjectStatus
from core.domain.heuristics import HeuristicWindow
from core.domain.project import AnalysisResult, Project
from core.pipeline.cache import (
    mark_step_completed,
    mark_step_failed,
    mark_step_running,
    should_skip_step,
)
from core.services.prescore_service import PrescoreService
from core.services.source_radar_service import SourceRadarService
from core.services.workspace_service import WorkspaceService
from core.utils.hashing import file_signature, sha256_json
from core.utils.paths import ensure_dir

logger = logging.getLogger(__name__)

STEP_NAME = "analyze"


def _provider_mode(provider_label: str | None) -> str:
    """Modo discreto p/ UI: 'gemini' | 'ollama'/'lmstudio' (local) | 'fallback'."""
    if not provider_label:
        return "fallback"
    name = provider_label.split(":", 1)[0].strip().lower()
    if name in {"gemini", "google"}:
        return "gemini"
    if name in {"ollama", "lmstudio", "local"}:
        return name
    if name in {"groq", "openrouter", "openai"}:
        return name
    return name or "fallback"


HEURISTIC_MAX_CLIPS = 3
HEURISTIC_MIN_SCORE = 55.0
HEURISTIC_MIN_SPEECH_DENSITY = 40.0
HEURISTIC_MAX_SILENCE_PENALTY = 20.0
HEURISTIC_MIN_DURATION_FIT = 60.0
HEURISTIC_MIN_GAP_S = 2.0
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


class CurateService:
    def __init__(self, workspace_service: WorkspaceService) -> None:
        self.ws = workspace_service

    def analyze(self, project: Project, force: bool = False) -> Project:
        self._ensure_prerequisites(project)
        cache_key = self._cache_key(project)

        if should_skip_step(project, STEP_NAME, cache_key, force):
            logger.info("Analyze step cache hit for project %s", project.project_id)
            if (
                project.artifacts.gemini_response_json
                and Path(project.artifacts.gemini_response_json).exists()
            ):
                project.status = ProjectStatus.ANALYZED
                self.ws.save_project(project)
                return project

        mark_step_running(project, STEP_NAME, cache_key, self.ws)
        if project.status == ProjectStatus.FAILED:
            project.status = ProjectStatus.TRANSCRIBED
            self.ws.save_project(project)

        radar_score: float | None = None
        if project.settings.source_radar_enabled:
            try:
                radar = SourceRadarService(self.ws).analyze(project, force=force)
                radar_score = float(radar.score)
            except Exception as exc:
                logger.warning("Source radar falhou (não fatal): %s", exc)

        project = PrescoreService(self.ws).score(project, force=force)
        preferred_windows = list(project.analysis.preferred_windows) if project.analysis else []

        try:
            analysis = project.analysis or AnalysisResult()
            project.analysis = analysis
            provider_label: str | None = None
            try:
                curator = GeminiCurator()
                project, response = curator.curate(project)
                provider_label = getattr(curator, "provider_label", None)
            except LLMError as exc:
                logger.warning("LLM indisponível (%s); usando curadoria heurística local", exc)
                project, response = self._heuristic_curation(project)
                provider_label = None

            if project.analysis is not None and preferred_windows:
                project.analysis.preferred_windows = preferred_windows
            candidates = self._postprocess_candidates(
                project, response, preferred_windows, provider_label, radar_score=radar_score
            )
            candidates = self._anchor_peak_frames(project, candidates)
            project.candidates = candidates
            analysis.video_summary = response.video_summary or analysis.video_summary
            analysis.language = response.language or analysis.language
            analysis.provider = _provider_mode(provider_label)
            project.status = ProjectStatus.ANALYZED

            artifacts = {
                "gemini_response_json": project.artifacts.gemini_response_json or "",
                "source_radar_json": project.artifacts.source_radar_json or "",
                "peak_frames_json": project.artifacts.peak_frames_json or "",
            }
            detail = f"via {provider_label}" if provider_label else "heurística local (sem LLM)"
            mark_step_completed(
                project,
                STEP_NAME,
                self.ws,
                artifacts=artifacts,
                message=f"Análise concluída: {len(candidates)} candidato(s) {detail}",
            )
            project.status = ProjectStatus.ANALYZED
            self.ws.save_project(project)
            logger.info(
                "Analyze completed for project %s (%d candidates)",
                project.project_id,
                len(candidates),
            )
            return project
        except Exception as exc:
            logger.exception("Analyze failed for project %s", project.project_id)
            mark_step_failed(project, STEP_NAME, self.ws, str(exc))
            raise

    @staticmethod
    def _ensure_prerequisites(project: Project) -> None:
        if not project.transcript or not project.transcript.segments:
            raise RuntimeError(
                "Projeto não possui transcrição. Execute a etapa de transcribe primeiro."
            )
        has_any_artifact = any(
            [
                project.artifacts.transcript_words_json,
                project.artifacts.transcript_segments_json,
                project.artifacts.transcript_srt,
            ]
        )
        if not has_any_artifact:
            # Transcript in memory is enough, but warn via error only if truly missing
            pass

    def _heuristic_curation(self, project: Project) -> tuple[Project, CurationResponse]:
        windows = list(project.analysis.preferred_windows) if project.analysis else []
        if not windows:
            raise RuntimeError(
                "Sem LLM e sem janelas de pré-score. Ative OPENCUT_PRESCORE_ENABLED "
                "ou configure um provider (Ollama/Gemini)."
            )

        selected = self._select_conservative_windows(windows)
        candidates: list[CuratedCandidate] = []
        for window in selected:
            text = self._window_text(project, window.start, window.end)
            sentences = [part.strip() for part in SENTENCE_RE.split(text) if part.strip()]
            hook = sentences[0] if sentences else text[:140]
            candidates.append(
                CuratedCandidate(
                    start_s=window.start,
                    end_s=window.end,
                    hook=hook[:140],
                    viral_score=window.local_score,
                    retention_score=window.local_score,
                    hook_strength=min(100.0, window.signals.hook_strength + 5.0),
                    reason=f"heurística conservadora ({window.reason})",
                    title=self._short_title(hook),
                    description=" ".join(sentences[:2])[:300],
                    hashtags=[],
                    editing_notes=[
                        "in-point e out-point em limites de segmento",
                        "corte sem sobreposição com outros clipes",
                    ],
                )
            )

        response = CurationResponse(
            video_summary="Curadoria heurística local (sem LLM).",
            language=(project.transcript.language if project.transcript else "") or "",
            candidates=candidates,
        )
        project.analysis = project.analysis or AnalysisResult()
        project.analysis.video_summary = response.video_summary
        project.analysis.language = response.language
        return project, response

    @classmethod
    def _select_conservative_windows(cls, windows: list[HeuristicWindow]) -> list[HeuristicWindow]:
        def passes(window: HeuristicWindow) -> bool:
            signals = window.signals
            return (
                window.local_score >= HEURISTIC_MIN_SCORE
                and signals.speech_density >= HEURISTIC_MIN_SPEECH_DENSITY
                and signals.silence_penalty <= HEURISTIC_MAX_SILENCE_PENALTY
                and signals.duration_fit >= HEURISTIC_MIN_DURATION_FIT
            )

        def rank(window: HeuristicWindow) -> tuple[int, float, float]:
            return (
                1 if window.signals.completeness >= 100 else 0,
                window.local_score,
                window.signals.hook_strength,
            )

        clean = sorted(
            (window for window in windows if passes(window) and rank(window)[0] == 1),
            key=rank,
            reverse=True,
        )
        chosen = cls._pick_non_overlapping(clean)
        if not chosen:
            fallback = sorted(
                (window for window in windows if passes(window)),
                key=rank,
                reverse=True,
            )
            chosen = cls._pick_non_overlapping(fallback)
        if chosen:
            return sorted(chosen, key=lambda window: window.start)
        return [max(windows, key=lambda window: window.local_score)]

    @staticmethod
    def _pick_non_overlapping(windows: list[HeuristicWindow]) -> list[HeuristicWindow]:
        chosen: list[HeuristicWindow] = []
        for window in windows:
            overlaps = any(
                window.start < other.end + HEURISTIC_MIN_GAP_S
                and window.end > other.start - HEURISTIC_MIN_GAP_S
                for other in chosen
            )
            if overlaps:
                continue
            chosen.append(window)
            if len(chosen) >= HEURISTIC_MAX_CLIPS:
                break
        return chosen

    @staticmethod
    def _window_text(project: Project, start: float, end: float) -> str:
        transcript = project.transcript
        if transcript is None:
            return ""
        parts = [
            segment.text.strip()
            for segment in transcript.segments
            if segment.end > start and segment.start < end and segment.text.strip()
        ]
        return " ".join(parts).strip()

    @staticmethod
    def _short_title(text: str) -> str:
        clean = re.sub(r"\s+", " ", text).strip()
        if len(clean) <= 60:
            return clean
        cut = clean[:60].rsplit(" ", 1)[0].rstrip(",.;:!?")
        return cut or clean[:60]

    @staticmethod
    def _cache_key(project: Project) -> str:
        settings = get_settings()
        payload: dict[str, object] = {
            "step": STEP_NAME,
            "gemini_model": project.settings.gemini_model,
            "llm_provider": settings.llm_provider,
            "llm_model": settings.llm_model,
            "llm_base_url": settings.llm_base_url,
            "prescore_enabled": settings.prescore_enabled,
            "prescore_version": settings.prescore_version,
            "prescore_multiplier": settings.prescore_multiplier,
            "prescore_min_score": settings.prescore_min_score,
            "max_candidates": project.settings.max_candidates,
            "min_clip_s": project.settings.min_clip_s,
            "max_clip_s": project.settings.max_clip_s,
            "default_format": str(
                getattr(project.settings.default_format, "value", project.settings.default_format)
            ),
            "language": project.settings.language,
            "source_radar_enabled": project.settings.source_radar_enabled,
            "rights_license": project.settings.rights_license,
            "rights_channel": project.settings.rights_channel,
            "peak_frame_enabled": project.settings.peak_frame_enabled,
            "peak_frame_search_s": project.settings.peak_frame_search_s,
            "peak_frame_sample_fps": project.settings.peak_frame_sample_fps,
        }
        for key, path_str in {
            "words": project.artifacts.transcript_words_json,
            "segments": project.artifacts.transcript_segments_json,
            "srt": project.artifacts.transcript_srt,
            "metadata": project.artifacts.metadata_json,
            "source_info": project.artifacts.source_info_json,
        }.items():
            if path_str:
                p = Path(path_str)
                if p.exists():
                    payload[key] = file_signature(p)
                else:
                    payload[key] = path_str
        # include prompt/schema signature if present
        for name in [
            "templates/prompts/curator_system.md",
            "templates/prompts/curator_schema.json",
        ]:
            p = Path(name)
            if p.exists():
                payload[name] = file_signature(p)
        return sha256_json(payload)

    def _postprocess_candidates(
        self,
        project: Project,
        response: CurationResponse,
        preferred_windows: list[HeuristicWindow] | None = None,
        provider_label: str | None = None,
        *,
        radar_score: float | None = None,
    ) -> list[ClipCandidate]:
        duration = self._video_duration(project)
        min_s = float(project.settings.min_clip_s)
        max_s = float(project.settings.max_clip_s)
        max_candidates = int(project.settings.max_candidates)

        processed: list[ClipCandidate] = []
        seen_ranges: list[tuple[float, float]] = []

        for raw in response.candidates:
            item = self._normalize_candidate(
                raw,
                duration,
                min_s,
                max_s,
                project,
                preferred_windows or [],
                provider_label,
                radar_score=radar_score,
            )
            if item is None:
                continue
            if self._is_duplicate(item.start, item.end, seen_ranges):
                continue
            seen_ranges.append((item.start, item.end))
            processed.append(item)

        # Sort by score desc, then hook_score desc
        processed.sort(key=lambda c: (c.score, c.hook_score, c.retention_score), reverse=True)
        processed = processed[:max_candidates]

        # Assign stable IDs
        for idx, c in enumerate(processed, start=1):
            c.id = f"clip_{idx:03d}"
        return processed

    @staticmethod
    def _video_duration(project: Project) -> float | None:
        if project.source.duration_s and project.source.duration_s > 0:
            return float(project.source.duration_s)
        if (
            project.transcript
            and project.transcript.duration_s
            and project.transcript.duration_s > 0
        ):
            return float(project.transcript.duration_s)
        if project.transcript and project.transcript.segments:
            return max((s.end for s in project.transcript.segments), default=0.0) or None
        return None

    def _normalize_candidate(
        self,
        raw: CuratedCandidate,
        duration: float | None,
        min_s: float,
        max_s: float,
        project: Project,
        preferred_windows: list[HeuristicWindow] | None = None,
        provider_label: str | None = None,
        *,
        radar_score: float | None = None,
    ) -> ClipCandidate | None:
        start = float(raw.start_s)
        end = float(raw.end_s)
        if end <= start:
            return None

        # Clamp to duration
        if duration and duration > 0:
            start = max(0.0, min(start, duration))
            end = max(0.0, min(end, duration))
            if end <= start:
                return None

        # Align to segment boundaries (optional, small tolerance)
        start, end = self._align_to_segments(start, end, project, tolerance_s=2.0)

        # Enforce duration bounds
        clip_dur = end - start
        if clip_dur < min_s:
            # try to expand within bounds
            needed = min_s - clip_dur
            pad_before = needed / 2
            pad_after = needed - pad_before
            start = max(0.0, start - pad_before)
            end = end + pad_after
            if duration and duration > 0:
                end = min(end, duration)
                if end - start < min_s:
                    start = max(0.0, end - min_s)
            clip_dur = end - start
            if clip_dur < min_s:
                return None

        if clip_dur > max_s:
            # trim from end, but keep at least min_s
            end = start + max_s
            if duration and duration > 0:
                end = min(end, duration)
                start = max(0.0, end - max_s)
            clip_dur = end - start
            if clip_dur < min_s or clip_dur > max_s + 0.5:
                if clip_dur < min_s:
                    return None

        # Final clamp
        if duration and duration > 0:
            start = max(0.0, min(start, duration))
            end = max(0.0, min(end, duration))
        if end <= start:
            return None
        clip_dur = end - start
        if clip_dur < min_s - 0.5 or clip_dur > max_s + 0.5:
            # allow small float tolerance; otherwise discard
            if clip_dur < min_s - 0.5 or clip_dur > max_s + 0.5:
                return None

        viral = self._clamp_score(raw.viral_score)
        retention = self._clamp_score(raw.retention_score)
        hook_strength = self._clamp_score(raw.hook_strength)
        clarity = round((viral + retention + hook_strength) / 3, 2)

        return ClipCandidate(
            id="clip_tmp",
            start=round(start, 3),
            end=round(end, 3),
            duration=round(clip_dur, 3),
            score=viral,
            hook_score=hook_strength,
            retention_score=retention,
            clarity_score=clarity,
            hook_text=(raw.hook or "").strip(),
            reason=(raw.reason or "").strip(),
            title=(raw.title or "").strip()[:120],
            description=(raw.description or "").strip(),
            hashtags=self._normalize_hashtags(raw.hashtags),
            status=CandidateStatus.SUGGESTED,
            source_signals=self._source_signals(
                project,
                start,
                end,
                preferred_windows or [],
                provider_label,
                radar_score=radar_score,
            ),
            editing_notes=[n.strip() for n in (raw.editing_notes or []) if n and n.strip()],
            editorial_headline=(raw.editorial_headline or "").strip()[:120],
            narrative_summary=(raw.narrative_summary or "").strip(),
            commentary_hook=(raw.commentary_hook or "").strip(),
            opening_script=(raw.opening_script or "").strip(),
            closing_script=(raw.closing_script or "").strip(),
        )

    @staticmethod
    def _align_to_segments(
        start: float, end: float, project: Project, tolerance_s: float = 2.0
    ) -> tuple[float, float]:
        transcript = project.transcript
        if not transcript or not transcript.segments:
            return start, end
        seg_starts = [s.start for s in transcript.segments]
        seg_ends = [s.end for s in transcript.segments]

        # nearest start
        best_start = start
        best_start_dist = tolerance_s + 1
        for s in seg_starts:
            d = abs(s - start)
            if d < best_start_dist:
                best_start_dist = d
                best_start = s
        if best_start_dist <= tolerance_s:
            start = best_start

        # nearest end
        best_end = end
        best_end_dist = tolerance_s + 1
        for e in seg_ends:
            d = abs(e - end)
            if d < best_end_dist:
                best_end_dist = d
                best_end = e
        if best_end_dist <= tolerance_s:
            end = best_end

        if end <= start:
            return start, end
        return start, end

    @staticmethod
    def _source_signals(
        project: Project,
        start: float,
        end: float,
        windows: list[HeuristicWindow],
        provider_label: str | None = None,
        *,
        radar_score: float | None = None,
    ) -> list[str]:
        signals = [f"llm:{provider_label}"] if provider_label else []
        if radar_score is not None:
            signals.append(f"radar:{radar_score:.0f}")
        best: HeuristicWindow | None = None
        best_ratio = 0.0
        for window in windows:
            overlap = min(end, window.end) - max(start, window.start)
            if overlap <= 0:
                continue
            ratio = overlap / max(1e-9, min(end - start, window.end - window.start))
            if ratio > best_ratio:
                best_ratio = ratio
                best = window
        if best is not None and best.local_score > 0:
            signals.append(f"heuristic:{best.local_score:.0f}")
        return signals

    def _anchor_peak_frames(
        self, project: Project, candidates: list[ClipCandidate]
    ) -> list[ClipCandidate]:
        if not candidates or not project.settings.peak_frame_enabled:
            return candidates
        source = project.source.local_video_path
        if not source:
            return candidates

        min_s = float(project.settings.min_clip_s)
        detector = PeakFrameDetector()
        entries: list[dict[str, object]] = []
        for candidate in candidates:
            original_start = candidate.start
            try:
                peak = detector.detect(
                    source,
                    candidate.start,
                    candidate.end,
                    min_clip_s=min_s,
                    search_s=float(project.settings.peak_frame_search_s),
                    sample_fps=float(project.settings.peak_frame_sample_fps),
                )
            except Exception as exc:
                logger.debug("Peak frame falhou para %s: %s", candidate.id, exc)
                peak = None

            if peak is None:
                entries.append(
                    {
                        "candidate_id": candidate.id,
                        "original_start": round(original_start, 3),
                        "end": round(candidate.end, 3),
                        "status": "no_peak",
                    }
                )
                continue

            adjusted = original_start
            max_start = candidate.end - min_s
            if peak.peak_t >= original_start + 0.2 and peak.peak_t <= max_start + 0.001:
                candidate.start = round(peak.peak_t, 3)
                candidate.duration = round(candidate.end - candidate.start, 3)
                candidate.source_signals.append(f"peak:{peak.peak_t:.1f}s")
                note = "in-point ancorado no pico visual"
                if note not in candidate.editing_notes:
                    candidate.editing_notes.append(note)
                adjusted = candidate.start

            entries.append(
                {
                    "candidate_id": candidate.id,
                    "original_start": round(original_start, 3),
                    "adjusted_start": round(adjusted, 3),
                    "end": round(candidate.end, 3),
                    "peak_t": peak.peak_t,
                    "score": peak.score,
                    "has_face": peak.has_face,
                    "motion": peak.motion,
                    "search_start": peak.search_start,
                    "search_end": peak.search_end,
                    "status": "adjusted" if adjusted > original_start + 0.001 else "kept",
                }
            )

        out = Path(project.workspace_dir) / "analysis" / "peak_frames.json"
        ensure_dir(out.parent)
        out.write_text(
            json.dumps(
                {"version": 1, "detector": "face+motion", "candidates": entries},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        project.artifacts.peak_frames_json = str(out)
        return candidates

    @staticmethod
    def _clamp_score(value: float) -> float:
        try:
            v = float(value)
        except Exception:
            v = 0.0
        return max(0.0, min(100.0, round(v, 2)))

    @staticmethod
    def _normalize_hashtags(tags: list[str]) -> list[str]:
        clean: list[str] = []
        seen = set()
        for t in tags or []:
            tag = str(t).strip()
            if not tag:
                continue
            if not tag.startswith("#"):
                tag = "#" + tag.lstrip("#")
            tag = "#" + "".join(ch for ch in tag[1:] if ch.isalnum() or ch in "_")
            if len(tag) <= 1:
                continue
            key = tag.lower()
            if key in seen:
                continue
            seen.add(key)
            clean.append(tag)
        return clean[:15]

    @staticmethod
    def _is_duplicate(
        start: float, end: float, seen: list[tuple[float, float]], overlap_threshold: float = 0.8
    ) -> bool:
        for s2, e2 in seen:
            inter = max(0.0, min(end, e2) - max(start, s2))
            union = max(end, e2) - min(start, s2)
            if union <= 0:
                continue
            if inter / union >= overlap_threshold:
                return True
            # also treat near-identical ranges as duplicate
            if abs(start - s2) < 1.0 and abs(end - e2) < 1.0:
                return True
        return False
