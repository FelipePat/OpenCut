from pydantic import BaseModel, Field


class HeuristicSignals(BaseModel):
    speech_density: float = Field(default=0, ge=0, le=100)
    hook_strength: float = Field(default=0, ge=0, le=100)
    hook_density: float = Field(default=0, ge=0, le=100)
    completeness: float = Field(default=0, ge=0, le=100)
    duration_fit: float = Field(default=0, ge=0, le=100)
    silence_penalty: float = Field(default=0, ge=0, le=100)


class HeuristicWindow(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    duration: float = Field(ge=0)
    local_score: float = Field(default=0, ge=0, le=100)
    signals: HeuristicSignals = Field(default_factory=HeuristicSignals)
    reason: str = ""
