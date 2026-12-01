"""Score determinístico de fonte para orientar a seleção de trechos."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from core.domain.enums import InputType
from core.domain.project import Project
from core.domain.source_radar import SourceRadarReport, SourceRadarSignals

SOURCE_RADAR_VERSION = "v1"

SOURCE_RADAR_WEIGHTS = {
    "license": 0.35,
    "duration": 0.20,
    "recency": 0.10,
    "channel": 0.15,
    "uniqueness": 0.15,
    "metadata": 0.05,
}

LICENSE_SCORES = {
    "own": 100.0,
    "public-domain": 95.0,
    "cc-by": 90.0,
    "permission": 85.0,
    "licensed": 80.0,
    "other": 55.0,
    "": 35.0,
}

LICENSE_ALIASES = {
    "own": ("own", "original", "proprio", "próprio", "minha", "meu"),
    "public-domain": ("public-domain", "public domain", "dominio publico", "domínio público"),
    "cc-by": ("cc-by", "cc by", "creative commons", "creativecommons"),
    "permission": ("permission", "permissao", "permissão", "autorizacao", "autorização"),
    "licensed": ("licensed", "licenciado", "licenciamento"),
}

REUPLOAD_TERMS = (
    "reupload",
    "re-upload",
    "compilado",
    "compilation",
    "melhores momentos",
    "tiktok",
    "shorts",
    "reaction",
    "react",
)

MIN_SOURCE_DURATION_S = 480.0


def normalize_license(value: str) -> str:
    lowered = (value or "").strip().casefold()
    if not lowered:
        return ""
    for key, aliases in LICENSE_ALIASES.items():
        for alias in aliases:
            pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
            if re.search(pattern, lowered):
                return key
    return "other"


def _license_score(value: str) -> float:
    return LICENSE_SCORES.get(normalize_license(value), LICENSE_SCORES["other"])


def _duration_score(duration_s: float | None) -> float:
    if duration_s is None or duration_s <= 0:
        return 50.0
    if duration_s >= MIN_SOURCE_DURATION_S:
        return 100.0
    return round(max(10.0, duration_s / MIN_SOURCE_DURATION_S * 100.0), 2)


def _parse_upload_date(info: dict[str, Any]) -> datetime | None:
    for key in ("upload_date", "release_date", "data_upload"):
        raw = info.get(key)
        if isinstance(raw, str):
            digits = "".join(ch for ch in raw if ch.isdigit())
            if len(digits) >= 8:
                try:
                    return datetime.strptime(digits[:8], "%Y%m%d").replace(tzinfo=UTC)
                except ValueError:
                    continue
    for key in ("timestamp", "release_timestamp"):
        raw = info.get(key)
        if isinstance(raw, int | float):
            try:
                return datetime.fromtimestamp(float(raw), UTC)
            except (OverflowError, OSError, ValueError):
                continue
    return None


def _recency_score(info: dict[str, Any], now: datetime | None = None) -> float:
    uploaded = _parse_upload_date(info)
    if uploaded is None:
        return 50.0
    reference = now or datetime.now(UTC)
    age_days = max(0, (reference - uploaded).days)
    if age_days <= 365:
        return 100.0
    if age_days <= 730:
        return 80.0
    if age_days <= 1825:
        return 60.0
    return 40.0


def _source_channel(project: Project, info: dict[str, Any]) -> str:
    return str(
        project.source.channel
        or info.get("channel")
        or info.get("uploader")
        or info.get("canal")
        or ""
    ).strip()


def _channel_score(project: Project, info: dict[str, Any]) -> float:
    expected = str(project.settings.rights_channel or "").strip().casefold()
    actual = _source_channel(project, info).casefold()
    if expected:
        if actual and (expected in actual or actual in expected):
            return 100.0
        return 25.0 if actual else 40.0
    if actual:
        return 60.0
    if project.source.local_video_path or project.source.input_type == InputType.LOCAL_FILE:
        return 70.0
    return 50.0


def _uniqueness_score(project: Project, info: dict[str, Any], channel_score: float) -> float:
    title = str(project.source.title or info.get("title") or info.get("titulo") or "").casefold()
    if any(term in title for term in REUPLOAD_TERMS):
        return 20.0
    license_key = normalize_license(project.settings.rights_license)
    if license_key == "own":
        return 100.0
    if license_key in {"public-domain", "cc-by", "permission", "licensed"}:
        return 85.0
    if project.source.video_id and channel_score >= 80:
        return 75.0
    return 55.0


def _metadata_score(info: dict[str, Any]) -> float:
    if not info:
        return 40.0
    rich_keys = {
        "upload_date",
        "timestamp",
        "release_timestamp",
        "view_count",
        "like_count",
        "channel",
        "uploader",
        "canal",
    }
    if len(rich_keys.intersection(info)) >= 2:
        return 100.0
    if rich_keys.intersection(info):
        return 70.0
    return 50.0


def evaluate_source_radar(
    project: Project,
    info: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
) -> SourceRadarReport:
    """Avalia a fonte usando apenas dados já conhecidos (sem rede)."""
    payload = info or {}
    license_key = normalize_license(project.settings.rights_license)
    channel_score = _channel_score(project, payload)
    signals = SourceRadarSignals(
        license=_license_score(project.settings.rights_license),
        duration=_duration_score(project.source.duration_s),
        recency=_recency_score(payload, now=now),
        channel=channel_score,
        uniqueness=_uniqueness_score(project, payload, channel_score),
        metadata=_metadata_score(payload),
    )
    score = round(
        sum(getattr(signals, key) * weight for key, weight in SOURCE_RADAR_WEIGHTS.items()), 2
    )

    flags: list[str] = []
    if not license_key:
        flags.append("Licença de origem não informada; defina OPENCUT_RIGHTS_LICENSE.")
    elif license_key == "other":
        flags.append("Licença não reconhecida; revise antes de publicar.")
    if (project.source.duration_s or 0) < MIN_SOURCE_DURATION_S:
        flags.append("Fonte curta (<8 min); pode faltar contexto para um corte longo.")
    if signals.recency < 60:
        flags.append("Fonte antiga (>3 anos); confirme se ainda é relevante.")
    if signals.channel < 50:
        flags.append("Canal da fonte difere de OPENCUT_RIGHTS_CHANNEL; confirme a autoria.")
    if signals.uniqueness < 40:
        flags.append("Título sugere reupload/compilação; verifique originalidade.")
    if signals.metadata < 50:
        flags.append("Metadata de origem ausente; o radar usou apenas dados do projeto.")

    cleared = score >= 60.0 and license_key not in {"", "other"}
    status = "cleared" if cleared else "needs_review"
    recommendation = (
        "Fonte com sinais suficientes; registre a licença e mantenha edição transformativa."
        if cleared
        else "Revise licença e origem antes de publicar; prefira fonte própria ou licenciada."
    )

    return SourceRadarReport(
        project_id=project.project_id,
        checked_at=now or datetime.now(UTC),
        score=max(0.0, min(100.0, score)),
        status=status,
        license=project.settings.rights_license,
        signals=signals,
        flags=flags,
        recommendation=recommendation,
    )
