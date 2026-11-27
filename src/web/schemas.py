from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    approve_all: bool = False
    skip_render: bool = False
    force: bool = False
    format: str | None = None
    no_jump_cut: bool = False
    no_auto_crop: bool = False


class ForceRequest(BaseModel):
    force: bool = False


class SettingsUpdate(BaseModel):
    default_format: str | None = None
    jump_cut_enabled: bool | None = None
    auto_crop_enabled: bool | None = None
    min_clip_s: float | None = Field(default=None, gt=0)
    max_clip_s: float | None = Field(default=None, gt=0)
    max_candidates: int | None = Field(default=None, ge=1)


class CandidateUpdate(BaseModel):
    start: float | None = Field(default=None, ge=0)
    end: float | None = Field(default=None, ge=0)
    title: str | None = None
    description: str | None = None
    hook_text: str | None = None
    hashtags: list[str] | None = None


class RenderRequest(BaseModel):
    candidate_ids: list[str] | None = None
    format: str | None = None
    force: bool = False
    no_jump_cut: bool = False
    no_auto_crop: bool = False
