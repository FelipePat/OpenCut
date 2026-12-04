import json
from pathlib import Path

import pytest

from core.adapters.ai.llm import LLMNotConfigured
from core.domain.curation import CuratedCandidate, CurationResponse
from core.domain.enums import CandidateStatus, InputType, ProjectStatus
from core.domain.project import AnalysisResult, ProjectSettings
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp
from core.services.curate_service import CurateService
from core.services.workspace_service import WorkspaceService


class FakeGeminiCurator:
    def __init__(self, response: CurationResponse | None = None, should_fail: bool = False):
        self.should_fail = should_fail
        self.calls = 0
        self.seen_windows = []
        self.response = response or CurationResponse(
            video_summary="Resumo",
            language="pt",
            candidates=[
                CuratedCandidate(
                    start_s=10.0,
                    end_s=40.0,
                    hook="Hook forte",
                    climax="Clímax",
                    closing="Fechamento",
                    viral_score=90,
                    retention_score=85,
                    hook_strength=88,
                    reason="Bom momento",
                    title="Título viral",
                    description="Descrição",
                    hashtags=["#podcast", "clips"],
                    editing_notes=["Cortar pausa"],
                )
            ],
        )

    def curate(self, project):
        self.calls += 1
        self.seen_windows = list(project.analysis.preferred_windows) if project.analysis else []
        if self.should_fail:
            raise RuntimeError("falha gemini")
        ws = Path(project.workspace_dir)
        analysis_dir = ws / "analysis"
        analysis_dir.mkdir(parents=True, exist_ok=True)
        response_path = analysis_dir / "gemini_response.json"
        payload = self.response.model_dump(mode="json")
        response_path.write_text(
            json.dumps({"parsed_payload": payload}, ensure_ascii=False), encoding="utf-8"
        )
        project.analysis = AnalysisResult(
            video_summary=self.response.video_summary,
            language=self.response.language,
            raw_response_path=str(response_path),
            preferred_windows=self.seen_windows,
        )
        project.artifacts.gemini_response_json = str(response_path)
        project.status = ProjectStatus.ANALYZED
        return project, self.response


def _make_transcribed_project(tmp_path: Path) -> tuple[WorkspaceService, object]:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(min_clip_s=20.0, max_clip_s=75.0, max_candidates=8),
    )
    # fake media/transcript artifacts
    source_dir = Path(project.workspace_dir) / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "source.mp4").write_bytes(b"fake")
    project.source.local_video_path = str(source_dir / "source.mp4")
    project.source.duration_s = 300.0

    tdir = Path(project.workspace_dir) / "transcripts"
    tdir.mkdir(parents=True, exist_ok=True)
    segments = [
        TranscriptSegment(start=0.0, end=10.0, text="Intro"),
        TranscriptSegment(start=10.0, end=40.0, text="Trecho viral muito bom"),
        TranscriptSegment(start=40.0, end=80.0, text="Continuação"),
        TranscriptSegment(start=80.0, end=120.0, text="Outro trecho"),
    ]
    words = [WordTimestamp(start=10.0, end=10.5, text="Trecho")]
    words_path = tdir / "transcript.words.json"
    segs_path = tdir / "transcript.segments.json"
    srt_path = tdir / "transcript.srt"
    words_path.write_text(json.dumps([w.model_dump(mode="json") for w in words]), encoding="utf-8")
    segs_path.write_text(
        json.dumps([s.model_dump(mode="json") for s in segments]), encoding="utf-8"
    )
    srt_path.write_text("1\n00:00:00,000 --> 00:00:10,000\nIntro\n", encoding="utf-8")

    project.transcript = Transcript(
        language="pt",
        model="small",
        duration_s=300.0,
        segments=segments,
        words=words,
        words_json_path=str(words_path),
        segments_json_path=str(segs_path),
        srt_path=str(srt_path),
    )
    project.artifacts.transcript_words_json = str(words_path)
    project.artifacts.transcript_segments_json = str(segs_path)
    project.artifacts.transcript_srt = str(srt_path)
    project.status = ProjectStatus.TRANSCRIBED
    ws.save_project(project)
    return ws, project


def test_analyze_generates_candidates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws, project = _make_transcribed_project(tmp_path)
    fake = FakeGeminiCurator()
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: fake)

    svc = CurateService(ws)
    project = svc.analyze(project)

    assert project.status == ProjectStatus.ANALYZED
    assert project.analysis is not None
    assert project.analysis.video_summary == "Resumo"
    assert project.artifacts.gemini_response_json
    assert Path(project.artifacts.gemini_response_json).exists()
    assert len(project.candidates) == 1
    c = project.candidates[0]
    assert c.id == "clip_001"
    assert c.status == CandidateStatus.SUGGESTED
    assert c.start == 10.0
    assert c.end == 40.0
    assert c.score == 90.0
    assert project.steps["analyze"].status == "completed"


def test_analyze_cache_and_force(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws, project = _make_transcribed_project(tmp_path)
    fake = FakeGeminiCurator()
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: fake)
    svc = CurateService(ws)

    p1 = svc.analyze(project)
    assert fake.calls == 1
    p2 = svc.analyze(ws.load_project(p1.project_id), force=False)
    assert fake.calls == 1
    assert p2.steps["analyze"].finished_at == p1.steps["analyze"].finished_at

    p3 = svc.analyze(ws.load_project(p1.project_id), force=True)
    assert fake.calls == 2
    assert p3.steps["analyze"].finished_at != p1.steps["analyze"].finished_at


def test_analyze_requires_transcript(tmp_path: Path) -> None:
    ws = WorkspaceService(tmp_path / "workspaces")
    project = ws.create_project(
        origin="https://youtube.com/watch?v=abc",
        input_type=InputType.YOUTUBE_URL,
        settings=ProjectSettings(),
    )
    svc = CurateService(ws)
    with pytest.raises(RuntimeError, match="transcrição"):
        svc.analyze(project)


def test_analyze_postprocess_filters_invalid_and_dedupes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, project = _make_transcribed_project(tmp_path)
    response = CurationResponse(
        video_summary="Resumo",
        language="pt",
        candidates=[
            CuratedCandidate(
                start_s=10,
                end_s=40,
                viral_score=80,
                retention_score=80,
                hook_strength=80,
                title="A",
            ),
            CuratedCandidate(
                start_s=10.2,
                end_s=40.2,
                viral_score=70,
                retention_score=70,
                hook_strength=70,
                title="Dup",
            ),
            CuratedCandidate(
                start_s=50,
                end_s=55,
                viral_score=99,
                retention_score=99,
                hook_strength=99,
                title="TooShort",
            ),
            CuratedCandidate(
                start_s=200,
                end_s=150,
                viral_score=99,
                retention_score=99,
                hook_strength=99,
                title="Invalid",
            ),
        ],
    )
    fake = FakeGeminiCurator(response=response)
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: fake)

    svc = CurateService(ws)
    project = svc.analyze(project)

    titles = [c.title for c in project.candidates]
    assert "A" in titles
    assert "Dup" not in titles
    assert "Invalid" not in titles
    # "TooShort" (5s) should be expanded to min_clip_s if possible; duration 300 allows expansion
    assert any(c.title == "TooShort" for c in project.candidates)
    expanded = next(c for c in project.candidates if c.title == "TooShort")
    assert expanded.duration >= 20.0 - 0.5
    assert [c.id for c in project.candidates] == [
        f"clip_{i:03d}" for i in range(1, len(project.candidates) + 1)
    ]


def test_analyze_propagates_editorial_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, project = _make_transcribed_project(tmp_path)
    response = CurationResponse(
        video_summary="Resumo",
        language="pt",
        candidates=[
            CuratedCandidate(
                start_s=10,
                end_s=40,
                viral_score=80,
                retention_score=80,
                hook_strength=80,
                title="A",
                editorial_headline="Título de gancho",
                narrative_summary="Tese autossuficiente.",
                commentary_hook="Roteiro de comentário curto.",
            ),
        ],
    )
    fake = FakeGeminiCurator(response=response)
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: fake)

    project = CurateService(ws).analyze(project)

    assert project.candidates, "esperava ao menos um candidato"
    c = project.candidates[0]
    assert c.editorial_headline == "Título de gancho"
    assert c.narrative_summary == "Tese autossuficiente."
    assert c.commentary_hook == "Roteiro de comentário curto."


def test_analyze_uses_prescore_windows_and_signal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENCUT_PRESCORE_ENABLED", "true")
    ws, project = _make_transcribed_project(tmp_path)
    fake = FakeGeminiCurator()
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: fake)

    project = CurateService(ws).analyze(project)

    assert project.steps["prescore"].status == "completed"
    assert fake.seen_windows
    assert project.analysis is not None
    assert project.analysis.preferred_windows == fake.seen_windows
    assert any(s.startswith("heuristic:") for s in project.candidates[0].source_signals)


def test_analyze_without_prescore_uses_full_transcript(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENCUT_PRESCORE_ENABLED", "false")
    ws, project = _make_transcribed_project(tmp_path)
    fake = FakeGeminiCurator()
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: fake)

    project = CurateService(ws).analyze(project)

    assert fake.seen_windows == []
    assert "prescore" not in project.steps


def test_gemini_prompt_narrows_segments_when_windows_present(tmp_path: Path) -> None:
    from core.adapters.ai.gemini_curator import GeminiCurator
    from core.domain.heuristics import HeuristicSignals, HeuristicWindow

    _, project = _make_transcribed_project(tmp_path)
    project.analysis = AnalysisResult(
        preferred_windows=[
            HeuristicWindow(
                start=10.0,
                end=40.0,
                duration=30.0,
                local_score=77.0,
                signals=HeuristicSignals(hook_strength=80.0),
            )
        ]
    )

    payload = json.loads(GeminiCurator._build_user_prompt(project))

    assert payload["candidate_windows"]
    assert len(payload["transcript_segments"]) < len(project.transcript.segments)
    assert all(
        segment["start"] >= 10.0 and segment["end"] <= 40.0
        for segment in payload["transcript_segments"]
    )


class FailingLLMCurator:
    provider_label = None

    def curate(self, project):
        raise LLMNotConfigured("sem LLM local")


class ProviderLabelCurator(FakeGeminiCurator):
    provider_label = "ollama:qwen2.5:3b"


def test_fallback_heuristic_uses_prescore_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENCUT_PRESCORE_ENABLED", "true")
    ws, project = _make_transcribed_project(tmp_path)
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: FailingLLMCurator())

    project = CurateService(ws).analyze(project)

    assert project.status == ProjectStatus.ANALYZED
    assert project.candidates
    assert all("heurística conservadora" in c.reason for c in project.candidates)
    assert project.steps["analyze"].status == "completed"
    assert "heurística" in (project.steps["analyze"].message or "")
    assert all(
        not signal.startswith("llm:")
        for candidate in project.candidates
        for signal in candidate.source_signals
    )


def test_fallback_requires_prescore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENCUT_PRESCORE_ENABLED", "false")
    ws, project = _make_transcribed_project(tmp_path)
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: FailingLLMCurator())

    with pytest.raises(RuntimeError, match="pré-score"):
        CurateService(ws).analyze(project)


def test_source_signals_use_provider_label(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws, project = _make_transcribed_project(tmp_path)
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: ProviderLabelCurator())

    project = CurateService(ws).analyze(project)

    assert project.candidates
    assert any(signal.startswith("llm:ollama:") for signal in project.candidates[0].source_signals)


def test_cache_key_changes_with_provider(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, project = _make_transcribed_project(tmp_path)
    import core.services.curate_service as mod

    monkeypatch.setenv("OPENCUT_LLM_PROVIDER", "ollama")
    key_ollama = mod.CurateService._cache_key(project)
    monkeypatch.setenv("OPENCUT_LLM_PROVIDER", "gemini")
    key_gemini = mod.CurateService._cache_key(project)

    assert key_ollama != key_gemini


def test_analyze_emits_source_radar_signal_and_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, project = _make_transcribed_project(tmp_path)
    source_dir = Path(project.workspace_dir) / "source"
    info_path = source_dir / "info.json"
    info_path.write_text(
        json.dumps(
            {
                "upload_date": "20261101",
                "view_count": 100_000,
                "channel": "Meu Canal",
                "title": "Fonte própria",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    project.artifacts.source_info_json = str(info_path)
    project.source.title = "Fonte própria"
    project.source.channel = "Meu Canal"
    project.settings.rights_license = "own"
    project.settings.rights_channel = "Meu Canal"
    ws.save_project(project)

    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: FakeGeminiCurator())
    project = CurateService(ws).analyze(project)

    assert project.artifacts.source_radar_json
    assert Path(project.artifacts.source_radar_json).exists()
    assert project.steps["source_radar"].status == "completed"
    assert any(signal.startswith("radar:") for signal in project.candidates[0].source_signals)


def test_analyze_anchors_peak_frame(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from core.adapters.vision.peak_frame import PeakFrameResult

    ws, project = _make_transcribed_project(tmp_path)
    import core.services.curate_service as mod

    monkeypatch.setattr(mod, "GeminiCurator", lambda: FakeGeminiCurator())

    class FakePeakDetector:
        def detect(self, source, start, end, **kwargs):
            return PeakFrameResult(
                peak_t=start + 1.25,
                score=60.0,
                has_face=True,
                motion=0.5,
                original_start=start,
                search_start=start,
                search_end=start + 3.0,
            )

    monkeypatch.setattr(mod, "PeakFrameDetector", FakePeakDetector)
    project = CurateService(ws).analyze(project)

    candidate = project.candidates[0]
    assert candidate.start == 11.25
    assert candidate.duration == 28.75
    assert any(signal.startswith("peak:") for signal in candidate.source_signals)
    assert project.artifacts.peak_frames_json
    payload = json.loads(Path(project.artifacts.peak_frames_json).read_text(encoding="utf-8"))
    assert payload["candidates"][0]["status"] == "adjusted"
