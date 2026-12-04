import hashlib
import hmac
import json
from datetime import UTC, datetime
from pathlib import Path

from core.config import get_settings
from core.domain.project import Project
from core.domain.provenance import ProvenanceRecord
from core.utils.paths import ensure_dir


class ProvenanceService:
    """Gera manifesto de autoria e uma marca d'água de metadados."""

    def __init__(self, secret: str | None = None) -> None:
        settings = get_settings()
        self.secret = secret if secret is not None else settings.provenance_secret

    def digest(self, payload: dict[str, object]) -> str:
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        if self.secret:
            return hmac.new(
                self.secret.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256
            ).hexdigest()
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _signature(self, payload: dict[str, object]) -> tuple[str, str, bool]:
        digest = self.digest(payload)
        algorithm = "hmac-sha256" if self.secret else "sha256"
        return digest, algorithm, bool(self.secret)

    @staticmethod
    def credit_line(project: Project) -> str:
        if not project.settings.rights_auto_credit:
            return ""
        parts = []
        if project.settings.rights_attribution:
            parts.append(project.settings.rights_attribution)
        elif project.source.channel:
            parts.append(project.source.channel)
        if project.settings.rights_license:
            parts.append(f"Licença: {project.settings.rights_license}")
        if project.source.origin:
            parts.append(f"Fonte: {project.source.origin}")
        return " | ".join(parts)

    def build_clip(
        self,
        project: Project,
        candidate_id: str,
        video_path: Path,
        ass_path: Path,
        srt_path: Path,
        audio_normalized: bool,
        jump_cut_applied: bool,
        auto_crop_applied: bool,
    ) -> ProvenanceRecord:
        candidate = next((c for c in project.candidates if c.id == candidate_id), None)
        payload: dict[str, object] = {
            "project_id": project.project_id,
            "kind": "clip",
            "candidate_id": candidate_id,
            "origin": project.source.origin,
            "start": getattr(candidate, "start", None),
            "end": getattr(candidate, "end", None),
            "audio_normalized": audio_normalized,
        }
        digest, algorithm, signed = self._signature(payload)
        return ProvenanceRecord(
            kind="clip",
            created_at=datetime.now(UTC),
            project_id=project.project_id,
            source={
                "origin": project.source.origin,
                "input_type": str(project.source.input_type),
                "video_id": project.source.video_id,
                "channel": project.source.channel,
                "title": project.source.title,
            },
            subject={
                "candidate_id": candidate_id,
                "title": getattr(candidate, "title", ""),
                "description": getattr(candidate, "description", ""),
                "start": getattr(candidate, "start", None),
                "end": getattr(candidate, "end", None),
            },
            rights={
                "license": project.settings.rights_license,
                "attribution": project.settings.rights_attribution or project.source.channel,
                "credit_line": self.credit_line(project),
            },
            audio={
                "normalized": audio_normalized,
                "target_lufs": project.settings.audio_target_lufs if audio_normalized else None,
                "true_peak": project.settings.audio_true_peak if audio_normalized else None,
                "lra": project.settings.audio_lra if audio_normalized else None,
                # Fase 5 — sinalização "conteúdo alterado/sintético"; TTS desativado por padrão.
                "synthetic_audio": False,
                "commentary": "human_or_external",
            },
            edits={"jump_cut": jump_cut_applied, "auto_crop": auto_crop_applied},
            artifacts={
                "video": str(video_path),
                "ass": str(ass_path),
                "srt": str(srt_path),
            },
            digest=digest,
            algorithm=algorithm,
            signed=signed,
        )

    def build_compilation(
        self,
        project: Project,
        order: list[str],
        video_path: Path,
        ass_path: Path,
        srt_path: Path,
        transition: str,
        digest_input: str,
    ) -> ProvenanceRecord:
        payload: dict[str, object] = {
            "project_id": project.project_id,
            "kind": "compilation",
            "order": order,
            "transition": transition,
            "input": digest_input,
        }
        digest, algorithm, signed = self._signature(payload)
        return ProvenanceRecord(
            kind="compilation",
            created_at=datetime.now(UTC),
            project_id=project.project_id,
            source={"origin": project.source.origin, "input_type": str(project.source.input_type)},
            subject={"order": order, "transition": transition},
            rights={
                "license": project.settings.rights_license,
                "attribution": project.settings.rights_attribution or project.source.channel,
                "credit_line": self.credit_line(project),
            },
            audio={"normalized": project.settings.audio_normalize_enabled},
            edits={"transition": transition},
            artifacts={"video": str(video_path), "ass": str(ass_path), "srt": str(srt_path)},
            digest=digest,
            algorithm=algorithm,
            signed=signed,
        )

    @staticmethod
    def save(record: ProvenanceRecord, path: Path) -> str:
        ensure_dir(path.parent)
        path.write_text(
            json.dumps(record.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return str(path)
