from pydantic import BaseModel, Field

from core.domain.enums import CandidateStatus


class ClipCandidate(BaseModel):
    id: str
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    duration: float = Field(ge=0)
    score: float = Field(default=0, ge=0, le=100)
    hook_score: float = Field(default=0, ge=0, le=100)
    retention_score: float = Field(default=0, ge=0, le=100)
    clarity_score: float = Field(default=0, ge=0, le=100)
    hook_text: str = ""
    reason: str = ""
    title: str = ""
    description: str = ""
    hashtags: list[str] = Field(default_factory=list)
    status: CandidateStatus = CandidateStatus.SUGGESTED
    source_signals: list[str] = Field(default_factory=list)
    editing_notes: list[str] = Field(default_factory=list)
