"""Diretórios de dados do usuário no Windows (%LOCALAPPDATA%\\OpenCut).

- Projetos/exports/logs persistentes em `data_dir`/`workspaces` (NÃO no repo Git).
- Arquivos temporários em `data_dir`/`tmp` (isolados; `tempfile` limpa seus próprios).
- Modelos `faster-whisper` em `data_dir`/`models`.
- Atualizações via Git NUNCA sobrescrevem `data_dir`.
"""

from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from core.config import Settings, get_settings


def default_data_dir() -> Path:
    """`%LOCALAPPDATA%\\OpenCut` no Windows; `~/.local/share/OpenCut` em outros SOs."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "OpenCut"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else (Path.home() / ".local" / "share")) / "OpenCut"


def data_dir(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    return Path(settings.data_dir) if settings.data_dir else default_data_dir()


def workspaces_dir(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    # `.env`/env OPENCUT_WORKSPACES_DIR vence; senão `data_dir/workspaces`.
    explicit = os.environ.get("OPENCUT_WORKSPACES_DIR")
    if explicit:
        return Path(explicit)
    return data_dir(settings) / "workspaces"


def temp_root(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    return Path(settings.temp_dir) if settings.temp_dir else data_dir(settings) / "tmp"


def models_dir(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    return (
        Path(settings.whisper_model_dir)
        if settings.whisper_model_dir
        else data_dir(settings) / "models"
    )


def ensure_data_dirs(settings: Settings | None = None) -> dict[str, str]:
    """Cria diretórios seguros; nunca no repo Git."""
    settings = settings or get_settings()
    d = data_dir(settings)
    paths = {
        "data_dir": d,
        "workspaces": workspaces_dir(settings),
        "temp": temp_root(settings),
        "models": models_dir(settings),
        "logs": d / "logs",
    }
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    return {k: str(v) for k, v in paths.items()}


@contextmanager
def temporary_dir(prefix: str = "opencut-", settings: Settings | None = None):
    """Temp isolado e limpo automaticamente; separado de projetos finais."""
    root = temp_root(settings)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=prefix, dir=str(root)) as tmp:
        yield Path(tmp)
