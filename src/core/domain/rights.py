from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

RIGHTS_SCHEMA = "opencut-rights/1"


class RightsFlag(BaseModel):
    candidate_id: str
    reason: str
    severity: str = "review"
    evidence: str = ""


class RightsReport(BaseModel):
    """Sinais de risco de direitos; nunca uma autorização legal."""

    model_config = ConfigDict(use_enum_values=True)

    schema_version: str = RIGHTS_SCHEMA
    project_id: str
    checked_at: datetime
    flags: list[RightsFlag] = Field(default_factory=list)
    auto_credit_applied: bool = False
    attribution: str = ""
    license: str = ""
    note: str = (
        "Relatório heurístico para revisão humana. "
        "Não detecta Content ID e não garante monetização."
    )
