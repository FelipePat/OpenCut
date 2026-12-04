from pydantic import BaseModel, Field

from core.domain.compilation import RenderKind
from core.domain.enums import OutputFormat, RenderStatus


class RenderResult(BaseModel):
    candidate_id: str
    format: OutputFormat = OutputFormat.VERTICAL_9_16
    status: RenderStatus = RenderStatus.PENDING
    render_kind: RenderKind = RenderKind.CLIP
    candidate_ids: list[str] = Field(default_factory=list)
    order: list[str] = Field(default_factory=list)
    transition: str | None = None
    video_path: str | None = None
    ass_path: str | None = None
    srt_path: str | None = None
    metadata_json_path: str | None = None
    metadata_txt_path: str | None = None
    thumbnail_path: str | None = None
    ffmpeg_log_path: str | None = None
    jump_cut_applied: bool = False
    auto_crop_applied: bool = False
    audio_normalized: bool = False
    # Fase 5 — comentário humano/externo (commentary.wav); sintético desativado por padrão
    commentary_applied: bool = False
    commentary_path: str | None = None
    synthetic_audio: bool = False
    provenance_digest: str | None = None
    error: str | None = None
