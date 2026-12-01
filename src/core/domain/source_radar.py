from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

SOURCE_RADAR_SCHEMA = "opencut-source-radar/1"


class SourceRadarSignals(BaseModel):
    license: float = Field(default=0, ge=0, le=100)
    duration: float = Field(default=0, ge=0, le=100)
    recency: float = Field(default=0, ge=0, le=100)
    channel: float = Field(default=0, ge=0, le=100)
    uniqueness: float = Field(default=0, ge=0, le=100)
    metadata: float = Field(default=0, ge=0, le=100)


class SourceRadarReport(BaseModel):
    """Score heurístico da fonte; não é uma autorização legal."""

    model_config = ConfigDict(use_enum_values=True)

    schema_version: str = SOURCE_RADAR_SCHEMA
    project_id: str
    checked_at: datetime
    score: float = Field(default=0, ge=0, le=100)
    status: str = "needs_review"
    license: str = ""
    signals: SourceRadarSignals = Field(default_factory=SourceRadarSignals)
    flags: list[str] = Field(default_factory=list)
    recommendation: str = ""
    note: str = (
        "Radar heurístico para orientar a seleção de fontes. "
        "Não detecta Content ID e não garante monetização."
    )
