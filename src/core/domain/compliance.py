from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

COMPLIANCE_SCHEMA = "opencut-compliance/1"


class ComplianceStatus(str, Enum):
    CLEARED = "cleared"
    NEEDS_REVIEW = "needs_review"
    BLOCKED = "blocked"


_STATUS_RANK = {
    ComplianceStatus.CLEARED.value: 0,
    ComplianceStatus.NEEDS_REVIEW.value: 1,
    ComplianceStatus.BLOCKED.value: 2,
}


def worst_status(values: list[str | ComplianceStatus]) -> ComplianceStatus:
    worst = ComplianceStatus.CLEARED
    for value in values:
        text = str(getattr(value, "value", value))
        if _STATUS_RANK.get(text, 1) > _STATUS_RANK[worst.value]:
            worst = ComplianceStatus(text)
    return worst


class LoudnessMetrics(BaseModel):
    integrated_lufs: float | None = None
    true_peak_dbtp: float | None = None
    lra_lu: float | None = None
    # v3.1.1 — 10th percentile do short-term loudness (dBFS); piso ≥ -45 dBFS. None se não medido.
    p10_db: float | None = None


class ComplianceCheck(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    name: str
    status: ComplianceStatus
    detail: str = ""
    value: str | None = None


class MediaTargetReport(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    target: str
    path: str
    kind: str = "render"
    status: ComplianceStatus
    checks: list[ComplianceCheck] = Field(default_factory=list)
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    has_audio: bool = False
    loudness: LoudnessMetrics | None = None


class ComplianceReport(BaseModel):
    """Piso técnico local; não substitui as políticas do YouTube."""

    model_config = ConfigDict(use_enum_values=True)

    schema_version: str = COMPLIANCE_SCHEMA
    project_id: str
    checked_at: datetime
    status: ComplianceStatus
    targets: list[MediaTargetReport] = Field(default_factory=list)
    note: str = (
        "QC técnico heurístico (duração, resolução, áudio, loudness e end card). "
        "Não detecta Content ID e não garante monetização."
    )
