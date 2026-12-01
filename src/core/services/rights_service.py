import json
import re
from datetime import UTC, datetime
from pathlib import Path

from core.domain.project import Project
from core.domain.rights import RightsFlag, RightsReport
from core.pipeline.cache import mark_step_completed, should_skip_step
from core.services.workspace_service import WorkspaceService
from core.utils.hashing import sha256_json
from core.utils.paths import ensure_dir

RISK_TERMS = (
    "música",
    "musica",
    "copyright",
    "direitos autorais",
    "som de",
    "áudio de",
    "audio de",
    "trecho de",
    "episódio de",
    "podcast de",
    "youtube.com",
    "youtu.be",
)
URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)


class RightsService:
    """Sinais heurísticos para revisão humana; não é detector de Content ID."""

    def __init__(self, ws: WorkspaceService) -> None:
        self.ws = ws

    def analyze(self, project: Project, force: bool = False) -> RightsReport:
        cache_key = sha256_json(
            {
                "rights": [
                    project.project_id,
                    project.settings.rights_license,
                    project.settings.rights_attribution,
                    project.settings.rights_auto_credit,
                    [c.id for c in project.candidates],
                ]
            }
        )
        if should_skip_step(project, "rights", cache_key, force):
            path = project.artifacts.rights_report_json
            if path and Path(path).exists():
                return RightsReport.model_validate(
                    json.loads(Path(path).read_text(encoding="utf-8"))
                )

        flags: list[RightsFlag] = []
        if not project.settings.rights_license:
            flags.append(
                RightsFlag(
                    candidate_id="project",
                    reason="Licença de origem não informada",
                    severity="info",
                    evidence="Defina OPENCUT_RIGHTS_LICENSE antes de publicar.",
                )
            )
        if not project.settings.rights_auto_credit and not project.settings.rights_attribution:
            flags.append(
                RightsFlag(
                    candidate_id="project",
                    reason="Crédito automático desativado sem atribuição manual",
                    severity="review",
                    evidence="Ative OPENCUT_RIGHTS_AUTO_CREDIT ou informe a atribuição.",
                )
            )

        segments = project.transcript.segments if project.transcript else []
        for candidate in project.candidates:
            if candidate.status.value not in {"approved", "rendered"}:
                continue
            words = [
                word.text.lower()
                for segment in segments
                if segment.start < candidate.end and segment.end > candidate.start
                for word in segment.words
            ]
            text = " ".join(words)
            evidence = next((term for term in RISK_TERMS if term in text), "")
            if not evidence and URL_RE.search(candidate.description or ""):
                evidence = "link externo na descrição"
            if evidence:
                flags.append(
                    RightsFlag(
                        candidate_id=candidate.id,
                        reason="Trecho com possível material de terceiros",
                        evidence=evidence,
                        severity="review",
                    )
                )

        report = RightsReport(
            project_id=project.project_id,
            checked_at=datetime.now(UTC),
            flags=flags,
            auto_credit_applied=project.settings.rights_auto_credit,
            attribution=project.settings.rights_attribution or project.source.channel or "",
            license=project.settings.rights_license,
        )
        out = Path(project.workspace_dir) / "analysis" / "rights_report.json"
        ensure_dir(out.parent)
        out.write_text(
            json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        project.artifacts.rights_report_json = str(out)
        mark_step_completed(
            project,
            "rights",
            self.ws,
            artifacts={"report": str(out)},
            message=f"{len(flags)} sinal(is)",
        )
        return report

    @staticmethod
    def summary(report: RightsReport) -> str:
        credit = "sim" if report.auto_credit_applied else "não"
        return f"{len(report.flags)} sinal(is) de revisão; crédito automático: {credit}"
