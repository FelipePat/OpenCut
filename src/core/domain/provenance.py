from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

PROVENANCE_SCHEMA = "opencut-provenance/1"


class ProvenanceRecord(BaseModel):
    """Manifesto de autoria, anexado como metadados e arquivo JSON."""

    model_config = ConfigDict(use_enum_values=True)

    schema_version: str = PROVENANCE_SCHEMA
    kind: str = "clip"
    created_at: datetime
    project_id: str
    source: dict[str, object] = Field(default_factory=dict)
    subject: dict[str, object] = Field(default_factory=dict)
    rights: dict[str, object] = Field(default_factory=dict)
    audio: dict[str, object] = Field(default_factory=dict)
    edits: dict[str, object] = Field(default_factory=dict)
    artifacts: dict[str, str] = Field(default_factory=dict)
    digest: str
    algorithm: str = "sha256"
    signed: bool = False
    note: str = (
        "Marca d'água de metadados para prova de autoria. "
        "Não é esteganografia nem substitui licença de uso."
    )
