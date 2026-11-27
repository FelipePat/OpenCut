from pydantic import BaseModel, Field


class WordTimestamp(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    text: str
    confidence: float | None = Field(default=None, ge=0, le=1)
    speaker: str | None = None


class TranscriptSegment(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    text: str
    speaker: str | None = None
    words: list[WordTimestamp] = Field(default_factory=list)


class Transcript(BaseModel):
    language: str | None = None
    model: str | None = None
    duration_s: float | None = Field(default=None, ge=0)
    segments: list[TranscriptSegment] = Field(default_factory=list)
    words: list[WordTimestamp] = Field(default_factory=list)
    srt_path: str | None = None
    words_json_path: str | None = None
    segments_json_path: str | None = None
