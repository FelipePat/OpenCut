from pydantic import BaseModel, ConfigDict, Field


class CuratedCandidate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    start_s: float = Field(ge=0)
    end_s: float = Field(ge=0)
    hook: str = ""
    climax: str = ""
    closing: str = ""
    viral_score: float = Field(default=0, ge=0, le=100)
    retention_score: float = Field(default=0, ge=0, le=100)
    hook_strength: float = Field(default=0, ge=0, le=100)
    reason: str = ""
    title: str = ""
    description: str = ""
    hashtags: list[str] = Field(default_factory=list)
    editing_notes: list[str] = Field(default_factory=list)
    # Fase 2.5 — edição transformativa (YPP 2027)
    editorial_headline: str = ""
    narrative_summary: str = ""
    commentary_hook: str = ""
    # Fase 5 — comentário / gancho editorial (roteiros p/ voz humana; sem TTS por padrão)
    opening_script: str = ""
    closing_script: str = ""


class CurationResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    video_summary: str = ""
    language: str = ""
    candidates: list[CuratedCandidate] = Field(default_factory=list)
