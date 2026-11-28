import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from core.domain.curation import CurationResponse
from core.domain.enums import ProjectStatus
from core.domain.project import Project
from core.utils.paths import ensure_dir


class GeminiCurator:
    def curate(self, project: Project) -> tuple[Project, CurationResponse]:
        if not project.transcript or not project.transcript.segments:
            raise RuntimeError(
                "Projeto não possui transcrição. Execute a etapa de transcribe primeiro."
            )

        api_key = self._resolve_api_key()
        model_name = project.settings.gemini_model or "gemini-2.5-flash"

        system_prompt = self._load_system_prompt()
        user_prompt = self._build_user_prompt(project)
        schema = self._load_schema()

        raw_text, raw_payload = self._call_gemini(
            api_key=api_key,
            model=model_name,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=schema,
        )

        ws = Path(project.workspace_dir)
        analysis_dir = ensure_dir(ws / "analysis")
        response_path = analysis_dir / "gemini_response.json"
        response_doc = {
            "model": model_name,
            "raw_text": raw_text,
            "parsed_payload": raw_payload,
        }
        response_path.write_text(
            json.dumps(response_doc, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        try:
            response = CurationResponse.model_validate(raw_payload)
        except ValidationError as exc:
            raise RuntimeError(
                f"Resposta do Gemini inválida para o schema esperado: {exc}"
            ) from exc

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
    def _resolve_api_key() -> str:
        import os

        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            # Try loading from .env via pydantic-settings config if present
            try:
                from core.config import get_settings

                api_key = get_settings().gemini_api_key
            except Exception:
                api_key = None
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY não configurada. Defina no .env ou nas variáveis de ambiente."
            )
        return api_key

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

    def _call_gemini(
        self,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        try:
            from google import genai  # type: ignore
        except Exception as exc:  # pragma: no cover
            raise RuntimeError(
                "google-genai não está instalado. Execute `uv sync` para instalar dependências."
            ) from exc

        client = genai.Client(api_key=api_key)

        config = self._build_config(genai, schema, system_prompt)
        try:
            response = client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=config,
            )
        except Exception as exc:
            raise RuntimeError(f"Falha ao chamar Gemini ({model}): {exc}") from exc

        raw_text = self._extract_text(response)
        if not raw_text:
            raise RuntimeError("Gemini retornou resposta vazia.")

        raw_payload = self._parse_json_text(raw_text)
        return raw_text, raw_payload

    @staticmethod
    def _build_config(genai_module, schema: dict[str, Any], system_prompt: str):
        # Try modern google-genai config shapes defensively
        types_mod = getattr(genai_module, "types", None)
        config_kwargs: dict[str, Any] = {
            "response_mime_type": "application/json",
            "system_instruction": system_prompt,
            "temperature": 0.4,
        }
        # Prefer response_json_schema (accepts JSON schema dict) where supported
        config_kwargs["response_json_schema"] = schema

        if types_mod is not None and hasattr(types_mod, "GenerateContentConfig"):
            try:
                return types_mod.GenerateContentConfig(**config_kwargs)
            except Exception:
                # fallback without response_json_schema
                cfg2 = dict(config_kwargs)
                cfg2.pop("response_json_schema", None)
                try:
                    return types_mod.GenerateContentConfig(**cfg2)
                except Exception:
                    return cfg2
        return config_kwargs

    @staticmethod
    def _extract_text(response: Any) -> str:
        # google-genai usually exposes .text
        text = getattr(response, "text", None)
        if isinstance(text, str) and text.strip():
            return text.strip()

        # Fallback: inspect candidates/parts
        try:
            candidates = getattr(response, "candidates", None) or []
            for cand in candidates:
                content = getattr(cand, "content", None)
                parts = getattr(content, "parts", None) or []
                texts = []
                for part in parts:
                    t = getattr(part, "text", None)
                    if isinstance(t, str):
                        texts.append(t)
                if texts:
                    return "\n".join(texts).strip()
        except Exception:
            pass

        # Last resort
        try:
            return str(response).strip()
        except Exception:
            return ""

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
