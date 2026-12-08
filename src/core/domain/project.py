from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from core.domain.candidate import ClipCandidate
from core.domain.enums import InputType, OutputFormat, ProjectStatus, StepStatus
from core.domain.heuristics import HeuristicWindow
from core.domain.render import RenderResult
from core.domain.transcript import Transcript

PROJECT_SCHEMA_VERSION = "1.0.0"


class SourceAsset(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    input_type: InputType
    origin: str
    video_id: str | None = None
    local_video_path: str | None = None
    title: str | None = None
    channel: str | None = None
    duration_s: float | None = Field(default=None, ge=0)
    # Metadados de autoria/proveniência (v2 Fase 1 / YPP 2027)
    author: str | None = None
    author_id: str | None = None
    channel_id: str | None = None
    license: str | None = None
    chapters: list[dict[str, Any]] = Field(default_factory=list)
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    fps: float | None = Field(default=None, ge=0)


class ProjectSettings(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    default_format: OutputFormat = OutputFormat.VERTICAL_9_16
    optional_formats: list[OutputFormat] = Field(
        default_factory=lambda: [OutputFormat.HORIZONTAL_16_9]
    )
    whisper_model: str = "small"
    whisper_device: str = "auto"
    whisper_compute_type: str = "int8"
    gemini_model: str = "gemini-2.5-flash"
    language: str = "auto"
    max_candidates: int = Field(default=8, ge=1)
    min_clip_s: float = Field(default=20.0, gt=0)
    max_clip_s: float = Field(default=75.0, gt=0)
    jump_cut_enabled: bool = True
    jump_cut_silence_s: float = Field(default=0.45, gt=0)
    jump_cut_padding_s: float = Field(default=0.10, ge=0)
    auto_crop_enabled: bool = True
    crop_mode: str = "single_speaker"
    crop_sample_fps: float = Field(default=2.0, gt=0)
    crop_smooth_window: int = Field(default=5, ge=1)
    subtitle_style: str = "viral_karaoke"
    subtitle_words_per_line: int = Field(default=3, ge=1, le=8)
    # Micro-zoom de ênfase (punch-in suave); 0 desliga o efeito.
    zoom_enabled: bool = True
    zoom_strength: float = Field(default=0.05, ge=0, le=0.25)
    zoom_max_pulses: int = Field(default=6, ge=0, le=12)

    compilation_enabled: bool = True
    compilation_strategy: str = "retention"
    # Fase 5 — usar commentary.wav opcional por candidato quando presente
    commentary_enabled: bool = True
    # Fase 2.5 — camada editorial visual (headline + crédito + card de fechamento)
    visual_editorial_enabled: bool = True
    compilation_transition: str = "cut"
    compilation_transition_s: float = Field(default=0.4, gt=0, le=5.0)

    audio_normalize_enabled: bool = True
    audio_target_lufs: float = Field(default=-14.0, ge=-30, le=-5)
    audio_true_peak: float = Field(default=-1.0, ge=-9, le=0)
    audio_lra: float = Field(default=11.0, ge=5, le=20)

    rights_license: str = ""
    rights_attribution: str = ""
    rights_channel: str = ""
    rights_auto_credit: bool = True

    source_radar_enabled: bool = True
    peak_frame_enabled: bool = True
    peak_frame_search_s: float = Field(default=3.0, gt=0, le=10)
    peak_frame_sample_fps: float = Field(default=4.0, gt=0, le=15)

    compliance_enabled: bool = False
    compliance_strict: bool = True
    compliance_min_duration_s: float = Field(default=3.0, gt=0)
    compliance_min_short_side: int = Field(default=720, ge=240)
    compliance_lufs_tolerance: float = Field(default=1.0, ge=0, le=6)
    compliance_end_card_s: float = Field(default=2.0, gt=0)


class ArtifactIndex(BaseModel):
    metadata_json: str | None = None
    source_info_json: str | None = None
    source_subtitles: list[str] = Field(default_factory=list)
    transcript_words_json: str | None = None
    transcript_segments_json: str | None = None
    transcript_srt: str | None = None
    heuristics_json: str | None = None
    gemini_response_json: str | None = None
    compilation_plan_json: str | None = None
    rights_report_json: str | None = None
    source_radar_json: str | None = None
    peak_frames_json: str | None = None
    compliance_json: str | None = None
    provenance_clips_json: str | None = None
    provenance_compilation_json: str | None = None
    scenes_json: str | None = None
    silences_json: str | None = None
    faces_json: str | None = None
    crop_path_json: str | None = None


class AnalysisResult(BaseModel):
    video_summary: str | None = None
    language: str | None = None
    raw_response_path: str | None = None
    preferred_windows: list[HeuristicWindow] = Field(default_factory=list)
    # LLM ativo na curadoria: 'gemini' | 'ollama'/'lmstudio'(local) | 'fallback' heurístico.
    provider: str | None = None


class StepRecord(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    status: StepStatus = StepStatus.PENDING
    started_at: datetime | None = None
    finished_at: datetime | None = None
    message: str | None = None
    cache_key: str | None = None
    artifacts: dict[str, str] = Field(default_factory=dict)


class PipelineError(BaseModel):
    stage: str
    message: str
    detail: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Project(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    schema_version: str = PROJECT_SCHEMA_VERSION
    project_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    status: ProjectStatus = ProjectStatus.CREATED
    workspace_dir: str
    source: SourceAsset
    settings: ProjectSettings = Field(default_factory=ProjectSettings)
    artifacts: ArtifactIndex = Field(default_factory=ArtifactIndex)
    transcript: Transcript | None = None
    analysis: AnalysisResult | None = None
    candidates: list[ClipCandidate] = Field(default_factory=list)
    compilation_order: list[str] = Field(default_factory=list)
    renders: list[RenderResult] = Field(default_factory=list)
    errors: list[PipelineError] = Field(default_factory=list)
    steps: dict[str, StepRecord] = Field(default_factory=dict)

    def touch(self) -> None:
        self.updated_at = datetime.now(UTC)
