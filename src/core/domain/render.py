from pydantic import BaseModel

from core.domain.enums import OutputFormat, RenderStatus


class RenderResult(BaseModel):
    candidate_id: str
    format: OutputFormat = OutputFormat.VERTICAL_9_16
    status: RenderStatus = RenderStatus.PENDING
    video_path: str | None = None
    ass_path: str | None = None
    srt_path: str | None = None
    metadata_json_path: str | None = None
    metadata_txt_path: str | None = None
    thumbnail_path: str | None = None
    ffmpeg_log_path: str | None = None
    jump_cut_applied: bool = False
    auto_crop_applied: bool = False
    error: str | None = None
