import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from core.adapters.media.ffprobe import MediaMetadata, probe_media
from core.adapters.media.loudness_probe import detect_black_segments, measure_loudness
from core.adapters.media.silence_detector import SilenceDetector
from core.domain.compliance import (
    ComplianceCheck,
    ComplianceReport,
    ComplianceStatus,
    LoudnessMetrics,
    MediaTargetReport,
    worst_status,
)
from core.domain.enums import RenderStatus
from core.domain.project import Project
from core.pipeline.cache import mark_step_completed, mark_step_running, should_skip_step
from core.services.workspace_service import WorkspaceService
from core.utils.hashing import file_signature, sha256_json
from core.utils.paths import ensure_dir

logger = logging.getLogger(__name__)

STEP_NAME = "compliance"

# Issue #2: buraco de silêncio no início do áudio renderizado (ex.: 0,74–3,00s).
_START_SILENCE_WINDOW_S = 5.0
_START_SILENCE_MIN_S = 0.25
_START_SILENCE_NOISE_DB = -50.0

Probe = Callable[[Path], MediaMetadata]
LoudnessProbe = Callable[..., LoudnessMetrics | None]
BlackProbe = Callable[..., list[tuple[float, float]] | None]
StartSilenceProbe = Callable[..., list[tuple[float, float]] | None]


def _detect_start_silences(
    path: Path,
    *,
    window_s: float = _START_SILENCE_WINDOW_S,
    min_duration_s: float = _START_SILENCE_MIN_S,
    noise_db: float = _START_SILENCE_NOISE_DB,
) -> list[tuple[float, float]] | None:
    intervals = SilenceDetector().detect(
        str(path),
        0.0,
        window_s,
        noise_db=noise_db,
        min_silence_s=min_duration_s,
    )
    return [(interval.start, interval.end) for interval in intervals]


def _check(
    name: str,
    status: ComplianceStatus,
    detail: str,
    value: str | None = None,
) -> ComplianceCheck:
    return ComplianceCheck(name=name, status=status, detail=detail, value=value)


class ComplianceService:
    """QC técnico local com degradação graciosa para `needs_review`."""

    def __init__(
        self,
        workspace_service: WorkspaceService,
        *,
        probe: Probe | None = None,
        loudness_probe: LoudnessProbe | None = None,
        black_probe: BlackProbe | None = None,
        silence_probe: StartSilenceProbe | None = None,
    ) -> None:
        self.ws = workspace_service
        self._probe = probe or probe_media
        self._loudness_probe = loudness_probe or measure_loudness
        self._black_probe = black_probe or detect_black_segments
        self._silence_probe = silence_probe or _detect_start_silences

    def evaluate(self, project: Project, force: bool = False) -> ComplianceReport:
        cache_key = self._cache_key(project)
        if should_skip_step(project, STEP_NAME, cache_key, force):
            cached = self._load_cached(project)
            if cached is not None:
                return cached

        mark_step_running(project, STEP_NAME, cache_key, self.ws)
        targets = [
            self._evaluate_target(project, name, kind, path)
            for name, kind, path in self._targets(project)
        ]
        if not targets:
            targets = [
                MediaTargetReport(
                    target="none",
                    path="",
                    kind="source",
                    status=ComplianceStatus.NEEDS_REVIEW,
                    checks=[
                        _check(
                            "media",
                            ComplianceStatus.NEEDS_REVIEW,
                            "Nenhum render concluído nem vídeo local para avaliar.",
                        )
                    ],
                )
            ]
        status = worst_status([target.status for target in targets])
        report = ComplianceReport(
            project_id=project.project_id,
            checked_at=datetime.now(UTC),
            status=status,
            targets=targets,
        )

        out = Path(project.workspace_dir) / "analysis" / "compliance.json"
        ensure_dir(out.parent)
        out.write_text(
            json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        project.artifacts.compliance_json = str(out)
        mark_step_completed(
            project,
            STEP_NAME,
            self.ws,
            artifacts={"report": str(out)},
            message=f"{status.value} ({len(targets)} alvo(s))",
        )
        logger.info("Compliance for %s: %s", project.project_id, status.value)
        return report

    def _targets(self, project: Project) -> list[tuple[str, str, str]]:
        targets: list[tuple[str, str, str]] = []
        for render in project.renders:
            status = str(getattr(render.status, "value", render.status))
            if status != RenderStatus.DONE.value or not render.video_path:
                continue
            kind = str(getattr(render.render_kind, "value", render.render_kind))
            targets.append((f"{kind}:{render.candidate_id}", kind, render.video_path))
        if targets:
            return targets
        if project.source.local_video_path:
            return [("source", "source", project.source.local_video_path)]
        return []

    def _evaluate_target(
        self, project: Project, target: str, kind: str, path_str: str
    ) -> MediaTargetReport:
        path = Path(path_str)
        checks: list[ComplianceCheck] = []
        if not path.exists():
            checks.append(
                _check("media", ComplianceStatus.BLOCKED, f"Arquivo não encontrado: {path}")
            )
            return MediaTargetReport(
                target=target,
                path=str(path),
                kind=kind,
                status=ComplianceStatus.BLOCKED,
                checks=checks,
            )

        try:
            metadata = self._probe(path)
        except FileNotFoundError as exc:
            checks.append(
                _check(
                    "media",
                    ComplianceStatus.NEEDS_REVIEW,
                    f"ffprobe indisponível; não foi possível validar: {exc}",
                )
            )
            return MediaTargetReport(
                target=target,
                path=str(path),
                kind=kind,
                status=ComplianceStatus.NEEDS_REVIEW,
                checks=checks,
            )
        except Exception as exc:
            checks.append(
                _check("media", ComplianceStatus.BLOCKED, f"Mídia ilegível ou corrompida: {exc}")
            )
            return MediaTargetReport(
                target=target,
                path=str(path),
                kind=kind,
                status=ComplianceStatus.BLOCKED,
                checks=checks,
            )

        settings = project.settings
        duration = metadata.duration_s
        if duration is None:
            checks.append(
                _check("duration", ComplianceStatus.NEEDS_REVIEW, "Duração desconhecida.")
            )
        elif duration < settings.compliance_min_duration_s:
            checks.append(
                _check(
                    "duration",
                    ComplianceStatus.BLOCKED,
                    f"{duration:.2f}s abaixo do mínimo de "
                    f"{settings.compliance_min_duration_s:.1f}s.",
                    value=f"{duration:.2f}s",
                )
            )
        else:
            checks.append(
                _check("duration", ComplianceStatus.CLEARED, f"{duration:.2f}s.", value="ok")
            )

        if metadata.width and metadata.height:
            short_side = min(metadata.width, metadata.height)
            if short_side < settings.compliance_min_short_side:
                checks.append(
                    _check(
                        "resolution",
                        ComplianceStatus.BLOCKED,
                        f"Lado curto {short_side}px < {settings.compliance_min_short_side}px.",
                        value=f"{metadata.width}x{metadata.height}",
                    )
                )
            else:
                checks.append(
                    _check(
                        "resolution",
                        ComplianceStatus.CLEARED,
                        f"{metadata.width}x{metadata.height}.",
                        value="ok",
                    )
                )
        else:
            checks.append(
                _check("resolution", ComplianceStatus.NEEDS_REVIEW, "Resolução desconhecida.")
            )

        has_audio = bool(metadata.audio_codec)
        if has_audio:
            checks.append(
                _check("audio", ComplianceStatus.CLEARED, f"Áudio: {metadata.audio_codec}.")
            )
        else:
            checks.append(_check("audio", ComplianceStatus.BLOCKED, "Sem faixa de áudio."))

        loudness: LoudnessMetrics | None = None
        if has_audio:
            try:
                loudness = self._loudness_probe(
                    path,
                    target_lufs=settings.audio_target_lufs,
                    true_peak=settings.audio_true_peak,
                    lra=settings.audio_lra,
                )
            except Exception as exc:
                logger.debug("Falha no loudness: %s", exc)
                loudness = None
            if loudness is None:
                checks.append(
                    _check(
                        "loudness",
                        ComplianceStatus.NEEDS_REVIEW,
                        "Não foi possível medir loudness (FFmpeg indisponível ou falhou).",
                    )
                )
            else:
                checks.extend(self._loudness_checks(project, loudness))

        try:
            black_segments = self._black_probe(path, min_duration_s=settings.compliance_end_card_s)
        except Exception as exc:
            logger.debug("Falha no blackdetect: %s", exc)
            black_segments = None
        if black_segments is None:
            checks.append(
                _check(
                    "end_card",
                    ComplianceStatus.NEEDS_REVIEW,
                    "Não foi possível verificar end card preto.",
                )
            )
        else:
            has_end_card = bool(
                duration
                and any(
                    end >= duration - 1.0 and (end - start) >= settings.compliance_end_card_s
                    for start, end in black_segments
                )
            )
            if has_end_card:
                checks.append(
                    _check(
                        "end_card",
                        ComplianceStatus.NEEDS_REVIEW,
                        "End card preto no final; revise retenção/CTA.",
                    )
                )
            else:
                checks.append(
                    _check("end_card", ComplianceStatus.CLEARED, "Sem end card preto longo.")
                )

        if has_audio:
            window_s = _START_SILENCE_WINDOW_S
            if duration:
                window_s = min(window_s, duration)
            try:
                start_silences = self._silence_probe(
                    path,
                    window_s=window_s,
                    min_duration_s=_START_SILENCE_MIN_S,
                    noise_db=_START_SILENCE_NOISE_DB,
                )
            except Exception as exc:
                logger.debug("Falha no silencedetect de início: %s", exc)
                start_silences = None
            if start_silences is None:
                checks.append(
                    _check(
                        "start_silence",
                        ComplianceStatus.NEEDS_REVIEW,
                        "Não foi possível verificar silêncio no início.",
                    )
                )
            else:
                hole = next(
                    (
                        (start, end)
                        for start, end in start_silences
                        if end - start > _START_SILENCE_MIN_S
                    ),
                    None,
                )
                if hole is not None:
                    checks.append(
                        _check(
                            "start_silence",
                            ComplianceStatus.NEEDS_REVIEW,
                            f"Silêncio de {hole[1] - hole[0]:.2f}s no início "
                            f"({hole[0]:.2f}s–{hole[1]:.2f}s); revise o render.",
                            value=f"{hole[1] - hole[0]:.2f}s",
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "start_silence",
                            ComplianceStatus.CLEARED,
                            f"Sem silêncio >{_START_SILENCE_MIN_S:.2f}s nos primeiros "
                            f"{window_s:.1f}s.",
                        )
                    )

        return MediaTargetReport(
            target=target,
            path=str(path),
            kind=kind,
            status=worst_status([check.status for check in checks]),
            checks=checks,
            duration_s=duration,
            width=metadata.width,
            height=metadata.height,
            fps=metadata.fps,
            has_audio=has_audio,
            loudness=loudness,
        )

    @staticmethod
    def _loudness_checks(project: Project, metrics: LoudnessMetrics) -> list[ComplianceCheck]:
        settings = project.settings
        checks: list[ComplianceCheck] = []
        target = settings.audio_target_lufs
        tolerance = settings.compliance_lufs_tolerance
        if metrics.integrated_lufs is None:
            checks.append(
                _check(
                    "loudness_integrated", ComplianceStatus.NEEDS_REVIEW, "Loudness desconhecido."
                )
            )
        elif abs(metrics.integrated_lufs - target) <= tolerance:
            checks.append(
                _check(
                    "loudness_integrated",
                    ComplianceStatus.CLEARED,
                    f"{metrics.integrated_lufs:.1f} LUFS (alvo {target:.1f} ±{tolerance:.1f}).",
                    value=f"{metrics.integrated_lufs:.1f} LUFS",
                )
            )
        else:
            checks.append(
                _check(
                    "loudness_integrated",
                    ComplianceStatus.NEEDS_REVIEW,
                    f"{metrics.integrated_lufs:.1f} LUFS fora do alvo "
                    f"{target:.1f} ±{tolerance:.1f}.",
                    value=f"{metrics.integrated_lufs:.1f} LUFS",
                )
            )

        if metrics.true_peak_dbtp is None:
            checks.append(
                _check("true_peak", ComplianceStatus.NEEDS_REVIEW, "True peak desconhecido.")
            )
        elif metrics.true_peak_dbtp > 0.0:
            checks.append(
                _check(
                    "true_peak",
                    ComplianceStatus.BLOCKED,
                    f"Clipping: {metrics.true_peak_dbtp:.1f} dBTP > 0 dBTP.",
                    value=f"{metrics.true_peak_dbtp:.1f} dBTP",
                )
            )
        elif metrics.true_peak_dbtp > settings.audio_true_peak:
            checks.append(
                _check(
                    "true_peak",
                    ComplianceStatus.NEEDS_REVIEW,
                    f"True peak {metrics.true_peak_dbtp:.1f} dBTP acima do alvo "
                    f"{settings.audio_true_peak:.1f}.",
                    value=f"{metrics.true_peak_dbtp:.1f} dBTP",
                )
            )
        else:
            checks.append(
                _check(
                    "true_peak",
                    ComplianceStatus.CLEARED,
                    f"{metrics.true_peak_dbtp:.1f} dBTP.",
                    value="ok",
                )
            )
        # v3.1.1 — p10 (short-term loudness 10th percentile) ≥ -45 dBFS. Só quando medido.
        if metrics.p10_db is not None:
            if metrics.p10_db >= -45.0:
                checks.append(
                    _check(
                        "loudness_p10",
                        ComplianceStatus.CLEARED,
                        f"p10 {metrics.p10_db:.1f} dBFS ≥ -45 dBFS.",
                        value=f"{metrics.p10_db:.1f} dBFS",
                    )
                )
            else:
                checks.append(
                    _check(
                        "loudness_p10",
                        ComplianceStatus.NEEDS_REVIEW,
                        f"p10 {metrics.p10_db:.1f} dBFS abaixo do piso -45 dBFS.",
                        value=f"{metrics.p10_db:.1f} dBFS",
                    )
                )
        return checks

    def _load_cached(self, project: Project) -> ComplianceReport | None:
        record = project.steps.get(STEP_NAME)
        candidates = [
            project.artifacts.compliance_json,
            record.artifacts.get("report") if record else None,
        ]
        for value in candidates:
            if not value:
                continue
            path = Path(value)
            if not path.exists():
                continue
            project.artifacts.compliance_json = str(path)
            try:
                return ComplianceReport.model_validate(json.loads(path.read_text(encoding="utf-8")))
            except Exception as exc:
                logger.warning("Compliance cache inválido (%s): %s", path, exc)
        return None

    def _cache_key(self, project: Project) -> str:
        settings = project.settings
        targets = []
        for name, kind, path_str in self._targets(project):
            path = Path(path_str)
            signature: object = str(path)
            try:
                if path.exists():
                    signature = file_signature(path)
            except OSError:
                signature = str(path)
            targets.append({"target": name, "kind": kind, "signature": signature})

        payload = {
            "step": STEP_NAME,
            "project_id": project.project_id,
            "targets": targets,
            "audio_target_lufs": settings.audio_target_lufs,
            "audio_true_peak": settings.audio_true_peak,
            "audio_lra": settings.audio_lra,
            "min_duration_s": settings.compliance_min_duration_s,
            "min_short_side": settings.compliance_min_short_side,
            "lufs_tolerance": settings.compliance_lufs_tolerance,
            "end_card_s": settings.compliance_end_card_s,
        }
        return sha256_json(payload)
