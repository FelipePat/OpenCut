from pydantic import BaseModel, Field

from core.domain.candidate import SubtitleOverride


class RunRequest(BaseModel):
    approve_all: bool = False
    skip_render: bool = False
    force: bool = False
    format: str | None = None
    no_jump_cut: bool = False
    no_auto_crop: bool = False
    loudnorm: bool = False


class ForceRequest(BaseModel):
    force: bool = False


class SettingsUpdate(BaseModel):
    default_format: str | None = None
    jump_cut_enabled: bool | None = None
    auto_crop_enabled: bool | None = None
    min_clip_s: float | None = Field(default=None, gt=0)
    max_clip_s: float | None = Field(default=None, gt=0)
    max_candidates: int | None = Field(default=None, ge=1)
    audio_normalize_enabled: bool | None = None
    audio_target_lufs: float | None = Field(default=None, ge=-30, le=-5)
    audio_true_peak: float | None = Field(default=None, ge=-9, le=0)
    audio_lra: float | None = Field(default=None, ge=5, le=20)
    rights_license: str | None = None
    rights_attribution: str | None = None
    rights_auto_credit: bool | None = None
    zoom_enabled: bool | None = None
    zoom_strength: float | None = Field(default=None, ge=0, le=0.25)
    zoom_max_pulses: int | None = Field(default=None, ge=0, le=12)


class CandidateUpdate(BaseModel):
    start: float | None = Field(default=None, ge=0)
    end: float | None = Field(default=None, ge=0)
    title: str | None = None
    editorial_headline: str | None = None
    description: str | None = None
    hook_text: str | None = None
    hashtags: list[str] | None = None
    crop_x: float | None = Field(default=None, ge=0, le=1)
    crop_vertical_bias: float | None = Field(default=None, ge=-0.5, le=0.5)
    subtitle_overrides: list[SubtitleOverride] | None = None


class SubtitleOverridesUpdate(BaseModel):
    overrides: list[SubtitleOverride] = Field(default_factory=list)


class RenderRequest(BaseModel):
    candidate_ids: list[str] | None = None
    format: str | None = None
    force: bool = False
    no_jump_cut: bool = False
    no_auto_crop: bool = False
    compile: bool = True
    order: list[str] | None = None
    transition: str | None = None
    transition_s: float | None = Field(default=None, gt=0, le=5.0)
    loudnorm: bool | None = None
    target_lufs: float | None = Field(default=None, ge=-30, le=-5)
