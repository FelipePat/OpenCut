from pydantic import BaseModel, Field

from core.domain.enums import CandidateStatus


class SubtitleOverride(BaseModel):
    """Texto editado para uma linha de legenda.

    A chave é o início da primeira palavra no tempo absoluto da transcrição:
    o jump cut muda o tempo de exibição, mas não o tempo de origem, então a
    edição continua válida depois da remontagem.
    """

    source_start: float = Field(ge=0)
    text: str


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
    # Fase 2.5 — edição transformativa (YPP 2027)
    editorial_headline: str = ""
    narrative_summary: str = ""
    commentary_hook: str = ""
    # Fase 5 — comentário / gancho editorial (roteiros p/ voz humana; sem TTS por padrão)
    opening_script: str = ""
    closing_script: str = ""
    # Ajustes de edição feitos na revisão (sobrescrevem a automação no render).
    crop_x: float | None = Field(default=None, ge=0, le=1)
    crop_vertical_bias: float = Field(default=0.0, ge=-0.5, le=0.5)
    subtitle_overrides: list[SubtitleOverride] = Field(default_factory=list)
