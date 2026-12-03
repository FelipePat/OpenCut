from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from core.config import Settings
from core.utils.paths import resolve_ffmpeg

REQUIRED_TEMPLATES = (
    "prompts/curator_system.md",
    "prompts/curator_schema.json",
    "subtitles/viral_short.ass",
)

# Providers that read the API key/base URL from the LLM settings.
KEYED_PROVIDERS = {"groq", "openrouter", "gemini", "openai"}


def _component(ok: bool, detail: str, *, critical: bool) -> dict[str, Any]:
    return {"ok": ok, "detail": detail, "critical": critical}


def _check_ffmpeg() -> dict[str, Any]:
    try:
        return _component(True, resolve_ffmpeg(), critical=True)
    except FileNotFoundError as exc:
        return _component(False, str(exc), critical=True)


def _check_ffprobe(ffmpeg_path: str | None) -> dict[str, Any]:
    probe = shutil.which("ffprobe")
    if probe is None and ffmpeg_path:
        sibling = Path(ffmpeg_path).with_name("ffprobe")
        if sibling.suffix.lower() != ".exe" and os.name == "nt":
            sibling = sibling.with_suffix(".exe")
        if sibling.is_file():
            probe = str(sibling)
    if probe is None:
        return _component(
            False,
            "ffprobe não encontrado. Instale FFmpeg e garanta que esteja no PATH.",
            critical=True,
        )
    return _component(True, probe, critical=True)


def _check_templates(templates_dir: Path) -> dict[str, Any]:
    missing = [name for name in REQUIRED_TEMPLATES if not (templates_dir / name).is_file()]
    if missing:
        return _component(
            False,
            f"Templates ausentes em {templates_dir}: {', '.join(missing)}.",
            critical=True,
        )
    return _component(True, str(templates_dir), critical=True)


def _check_workspaces(workspaces_dir: Path) -> dict[str, Any]:
    probe: Path | None = None
    try:
        workspaces_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=workspaces_dir, prefix=".health-", delete=False
        ) as handle:
            probe = Path(handle.name)
            handle.write(b"ok")
    except OSError as exc:
        return _component(
            False, f"Workspaces não gravável ({workspaces_dir}): {exc}", critical=True
        )
    finally:
        if probe is not None:
            probe.unlink(missing_ok=True)
    return _component(True, str(workspaces_dir), critical=True)


def _check_frontend(frontend_dist: Path) -> dict[str, Any]:
    index = frontend_dist / "index.html"
    if not index.is_file():
        return _component(
            False,
            f"SPA não compilada em {frontend_dist}. Execute `npm run build` em frontend/.",
            critical=False,
        )
    return _component(True, str(index), critical=False)


def _check_llm(settings: Settings) -> dict[str, Any]:
    provider = (settings.llm_provider or "auto").strip().lower()
    if provider in {"auto", "none"}:
        return _component(
            True, f"provider={provider} (fallback heurístico disponível)", critical=False
        )
    if provider in KEYED_PROVIDERS:
        key = settings.llm_api_key or (settings.gemini_api_key if provider == "gemini" else "")
        if not key:
            return _component(
                False,
                f"provider={provider} sem chave; usando fallback heurístico.",
                critical=False,
            )
        return _component(True, f"provider={provider}", critical=False)
    return _component(
        True,
        f"provider={provider} (Ollama/LM Studio local)",
        critical=False,
    )


def check_health(settings: Settings, frontend_dist: Path | None = None) -> dict[str, Any]:
    """Valida as dependências reais do runtime sem alterar dados do usuário."""
    ffmpeg = _check_ffmpeg()
    components: dict[str, dict[str, Any]] = {
        "ffmpeg": ffmpeg,
        "ffprobe": _check_ffprobe(ffmpeg["detail"] if ffmpeg["ok"] else None),
        "templates": _check_templates(settings.templates_dir),
        "workspaces": _check_workspaces(settings.workspaces_dir),
        "llm": _check_llm(settings),
    }
    if frontend_dist is not None:
        components["frontend"] = _check_frontend(frontend_dist)
    ok = all(component["ok"] for component in components.values() if component["critical"])
    return {"ok": ok, "components": components}
