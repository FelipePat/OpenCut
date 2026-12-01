from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, Field

from core.domain.enums import OutputFormat


class CompilationTransition(str, Enum):
    CUT = "cut"
    FADE = "fade"


class RenderKind(str, Enum):
    CLIP = "clip"
    COMPILATION = "compilation"


class KeptInterval(BaseModel):
    src_start: float
    src_end: float
    dst_start: float
    dst_end: float


class CropPoint(BaseModel):
    t: float
    cx: float
    cy: float = 0.5


class CompilationClip(BaseModel):
    candidate_id: str
    video_path: Path
    source_start: float
    source_end: float
    kept_segments: list[KeptInterval] = Field(default_factory=list)
    crop_keyframes: list[CropPoint] = Field(default_factory=list)
    offset_s: float = 0.0
    duration_s: float
    title: str = ""


class CompilationChapter(BaseModel):
    time_s: float
    title: str


class CompilationPlan(BaseModel):
    format: OutputFormat
    strategy: str
    transition: CompilationTransition
    transition_s: float
    order: list[str]
    clips: list[CompilationClip]
    total_duration_s: float
    chapters: list[CompilationChapter] = Field(default_factory=list)


class EditPlanLike(Protocol):
    """Minimum edit information needed to place a clip on the compilation timeline."""

    kept_segments: list[Any] | None
    crop_keyframes: list[Any] | None


def parse_transition(value: str | CompilationTransition | None) -> CompilationTransition:
    if value is None:
        return CompilationTransition.CUT
    if isinstance(value, CompilationTransition):
        return value
    try:
        return CompilationTransition(str(value).strip().lower())
    except ValueError as exc:
        raise ValueError(f"Transição inválida: {value}. Use 'cut' ou 'fade'.") from exc
