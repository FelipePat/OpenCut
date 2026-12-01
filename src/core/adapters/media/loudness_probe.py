"""Medições de loudness e end card preto via FFmpeg (sem dependência paga)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from core.domain.compliance import LoudnessMetrics
from core.utils.paths import resolve_ffmpeg
from core.utils.subprocess_runner import CommandResult, run_command

logger = logging.getLogger(__name__)

Runner = Callable[[list[str]], CommandResult]

_BLACK_RE = re.compile(
    r"black_start:\s*([0-9.]+)\s+black_end:\s*([0-9.]+)\s+black_duration:\s*([0-9.]+)",
    re.IGNORECASE,
)


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"", "-inf", "inf", "nan", "none"}:
        return None
    try:
        return round(float(text), 3)
    except ValueError:
        return None


def extract_loudnorm_json(text: str) -> dict[str, Any] | None:
    start = text.rfind("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def parse_loudnorm_text(text: str) -> LoudnessMetrics | None:
    payload = extract_loudnorm_json(text)
    if payload is None:
        return None
    return LoudnessMetrics(
        integrated_lufs=_to_float(payload.get("input_i")),
        true_peak_dbtp=_to_float(payload.get("input_tp")),
        lra_lu=_to_float(payload.get("input_lra")),
    )


def measure_loudness(
    path: str | Path,
    *,
    target_lufs: float = -14.0,
    true_peak: float = -1.0,
    lra: float = 11.0,
    runner: Runner = run_command,
) -> LoudnessMetrics | None:
    try:
        ffmpeg = resolve_ffmpeg()
    except FileNotFoundError as exc:
        logger.info("Loudness indisponível: %s", exc)
        return None

    command = [
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-i",
        str(path),
        "-af",
        f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}:print_format=json",
        "-f",
        "null",
        "-",
    ]
    try:
        result = runner(command)
    except (FileNotFoundError, OSError) as exc:
        logger.info("Falha ao executar loudnorm: %s", exc)
        return None
    if result.returncode != 0 and not (result.stderr or result.stdout):
        return None
    return parse_loudnorm_text(result.stderr or result.stdout)


def parse_blackdetect(text: str) -> list[tuple[float, float]]:
    segments: list[tuple[float, float]] = []
    for match in _BLACK_RE.finditer(text):
        try:
            start = float(match.group(1))
            end = float(match.group(2))
        except ValueError:
            continue
        if end > start:
            segments.append((round(start, 3), round(end, 3)))
    return segments


def detect_black_segments(
    path: str | Path,
    *,
    min_duration_s: float = 2.0,
    runner: Runner = run_command,
) -> list[tuple[float, float]] | None:
    try:
        ffmpeg = resolve_ffmpeg()
    except FileNotFoundError as exc:
        logger.info("Blackdetect indisponível: %s", exc)
        return None

    command = [
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-i",
        str(path),
        "-vf",
        f"blackdetect=d={min_duration_s}:pix_th=0.10",
        "-an",
        "-f",
        "null",
        "-",
    ]
    try:
        result = runner(command)
    except (FileNotFoundError, OSError) as exc:
        logger.info("Falha ao executar blackdetect: %s", exc)
        return None
    if result.returncode != 0:
        return None
    return parse_blackdetect(result.stderr or result.stdout)
