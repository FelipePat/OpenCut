import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from core.adapters.ai.llm import build_provider_from_settings, estimate_tokens
from core.domain.curation import CurationResponse
from core.domain.enums import ProjectStatus
from core.domain.project import Project
from core.utils.paths import ensure_dir


class GeminiCurator:
    def __init__(self) -> None:
        self.provider_label: str | None = None

    def curate(self, project: Project) -> tuple[Project, CurationResponse]:
        if not project.transcript or not project.transcript.segments:
            raise RuntimeError(
                "Projeto não possui transcrição. Execute a etapa de transcribe primeiro."
            )

        system_prompt = self._load_system_prompt()
        user_prompt = self._build_user_prompt(project)
        schema = self._load_schema()

        provider = build_provider_from_settings(model_override=project.settings.gemini_model)
        self.provider_label = f"{provider.config.provider}:{provider.config.model}"

        raw_text = provider.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=schema,
        )
        raw_payload = self._parse_json_text(raw_text)

        ws = Path(project.workspace_dir)
        analysis_dir = ensure_dir(ws / "analysis")
        response_path = analysis_dir / "gemini_response.json"
        response_doc = {
            "provider": provider.config.provider,
            "model": provider.config.model,
            "prompt_chars": len(system_prompt) + len(user_prompt),
            "prompt_tokens_est": estimate_tokens(system_prompt + user_prompt),
            "raw_text": raw_text,
            "parsed_payload": raw_payload,
        }
        response_path.write_text(
            json.dumps(response_doc, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        try:
            response = CurationResponse.model_validate(raw_payload)
        except ValidationError as exc:
            raise RuntimeError(f"Resposta do LLM inválida para o schema esperado: {exc}") from exc

        from core.domain.project import AnalysisResult

        preferred_windows = list(project.analysis.preferred_windows) if project.analysis else []
        project.analysis = AnalysisResult(
            video_summary=response.video_summary or None,
            language=response.language or project.transcript.language,
            raw_response_path=str(response_path),
            preferred_windows=preferred_windows,
        )
        project.artifacts.gemini_response_json = str(response_path)
        project.status = ProjectStatus.ANALYZED
        project.touch()
        return project, response

    @staticmethod
    def _resolve_templates_dir() -> Path:
        try:
            from core.config import get_settings

            return get_settings().templates_dir
        except Exception:
            return Path("templates")

    @classmethod
    def _load_system_prompt(cls) -> str:
        templates_dir = cls._resolve_templates_dir()
        candidates = [
            templates_dir / "prompts" / "curator_system.md",
            Path("templates/prompts/curator_system.md"),
        ]
        for prompt_path in candidates:
            if prompt_path.exists():
                return prompt_path.read_text(encoding="utf-8")
        return (
            "Você é um editor especialista em cortes virais para YouTube Shorts. "
            "Retorne somente JSON válido com video_summary, language e candidates[]."
        )

    @classmethod
    def _load_schema(cls) -> dict[str, Any]:
        templates_dir = cls._resolve_templates_dir()
        candidates = [
            templates_dir / "prompts" / "curator_schema.json",
            Path("templates/prompts/curator_schema.json"),
        ]
        for schema_path in candidates:
            if schema_path.exists():
                try:
                    return json.loads(schema_path.read_text(encoding="utf-8"))
                except Exception:
                    pass
        return {
            "type": "object",
            "required": ["video_summary", "language", "candidates"],
            "properties": {
                "video_summary": {"type": "string"},
                "language": {"type": "string"},
                "candidates": {"type": "array", "items": {"type": "object"}},
            },
        }

    @staticmethod
    def _build_user_prompt(project: Project) -> str:
        transcript = project.transcript
        assert transcript is not None
        settings = project.settings

        all_segments = [
            {
                "start": round(seg.start, 3),
                "end": round(seg.end, 3),
                "text": seg.text,
            }
            for seg in transcript.segments
        ]

        windows = project.analysis.preferred_windows if project.analysis else []
        candidate_windows: list[dict[str, object]] = []
        segments = all_segments
        if windows:
            narrowed: list[dict[str, object]] = []
            seen: set[tuple[float, float]] = set()
            for window in windows:
                for seg in transcript.segments:
                    if seg.end <= window.start or seg.start >= window.end:
                        continue
                    key = (round(seg.start, 3), round(seg.end, 3))
                    if key in seen:
                        continue
                    seen.add(key)
                    narrowed.append(
                        {
                            "start": key[0],
                            "end": key[1],
                            "text": seg.text,
                        }
                    )
            if narrowed:
                segments = narrowed
                candidate_windows = [
                    {
                        "start": round(window.start, 3),
                        "end": round(window.end, 3),
                        "local_score": window.local_score,
                        "signals": window.signals.model_dump(),
                    }
                    for window in windows
                ]

        # Keep prompt bounded; if very large, include first N segments (v1 simple guard)
        max_segments = 1200
        truncated = False
        if len(segments) > max_segments:
            segments = segments[:max_segments]
            truncated = True

        notes: list[str] = [
            "Use apenas os timestamps e texto fornecidos. Não invente fatos fora da transcrição.",
            "Escolha trechos autocontidos com hook forte, clímax e fechamento.",
            "Evite cortar frase no meio; prefira limites naturais de fala.",
        ]
        if candidate_windows:
            notes.append(
                "candidate_windows são sugestões locais; você pode ajustar os limites "
                "dentro de cada janela."
            )
        payload = {
            "task": "Selecione os melhores candidatos de corte viral para YouTube.",
            "constraints": {
                "default_format": str(
                    getattr(settings.default_format, "value", settings.default_format)
                ),
                "max_candidates": settings.max_candidates,
                "min_clip_s": settings.min_clip_s,
                "max_clip_s": settings.max_clip_s,
                "target_platform": "YouTube Shorts / YouTube",
            },
            "video": {
                "title": project.source.title,
                "channel": project.source.channel,
                "duration_s": project.source.duration_s or transcript.duration_s,
                "language": transcript.language,
            },
            "transcript_segments": segments,
            "candidate_windows": candidate_windows,
            "notes": notes,
        }
        if truncated:
            notes.append(
                "A transcrição foi truncada por tamanho; "
                "priorize os melhores trechos dentro do conteúdo fornecido."
            )

        return json.dumps(payload, ensure_ascii=False)

    @staticmethod
    def _parse_json_text(text: str) -> dict[str, Any]:
        cleaned = text.strip()
        # Strip markdown fences if present
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()

        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            # Try to extract first JSON object
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                parsed = json.loads(cleaned[start : end + 1])
            else:
                raise
        if not isinstance(parsed, dict):
            raise RuntimeError("Resposta do Gemini não é um objeto JSON.")
        return parsed
