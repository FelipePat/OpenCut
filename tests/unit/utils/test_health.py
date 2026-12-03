from __future__ import annotations

from pathlib import Path

import pytest

from core.config import Settings
from core.utils import health


def _settings(tmp_path: Path, *, provider: str = "none") -> Settings:
    templates = tmp_path / "templates"
    for relative in health.REQUIRED_TEMPLATES:
        target = templates / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("template", encoding="utf-8")
    return Settings(
        OPENCUT_WORKSPACES_DIR=str(tmp_path / "workspaces"),
        OPENCUT_TEMPLATES_DIR=str(templates),
        OPENCUT_LLM_PROVIDER=provider,
        OPENCUT_LLM_API_KEY="",
        GEMINI_API_KEY="",
    )


@pytest.fixture()
def fake_binaries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "resolve_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(health.shutil, "which", lambda name: name)


def test_health_ok_with_all_required_components(tmp_path: Path, fake_binaries) -> None:
    frontend = tmp_path / "dist"
    frontend.mkdir()
    (frontend / "index.html").write_text("<div id=root></div>", encoding="utf-8")

    report = health.check_health(_settings(tmp_path), frontend)

    assert report["ok"] is True
    assert all(component["ok"] for component in report["components"].values())
    assert report["components"]["frontend"]["critical"] is False


def test_health_fails_when_required_template_is_missing(tmp_path: Path, fake_binaries) -> None:
    settings = _settings(tmp_path)
    (settings.templates_dir / health.REQUIRED_TEMPLATES[0]).unlink()

    report = health.check_health(settings)

    assert report["ok"] is False
    assert report["components"]["templates"]["ok"] is False
    assert report["components"]["templates"]["critical"] is True


def test_health_fails_when_ffmpeg_is_missing(tmp_path: Path, fake_binaries, monkeypatch) -> None:
    def missing() -> str:
        raise FileNotFoundError("ffmpeg não encontrado")

    monkeypatch.setattr(health, "resolve_ffmpeg", missing)

    report = health.check_health(_settings(tmp_path))

    assert report["ok"] is False
    assert report["components"]["ffmpeg"]["ok"] is False
    assert report["components"]["ffmpeg"]["critical"] is True


def test_health_fails_when_workspaces_are_not_writable(
    tmp_path: Path, fake_binaries, monkeypatch
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise OSError("disco cheio")

    monkeypatch.setattr(health.tempfile, "NamedTemporaryFile", broken)

    report = health.check_health(_settings(tmp_path))

    assert report["ok"] is False
    assert report["components"]["workspaces"]["ok"] is False


def test_missing_frontend_build_is_only_a_warning(tmp_path: Path, fake_binaries) -> None:
    report = health.check_health(_settings(tmp_path), tmp_path / "missing-dist")

    assert report["ok"] is True
    assert report["components"]["frontend"]["ok"] is False
    assert report["components"]["frontend"]["critical"] is False


def test_keyed_llm_provider_without_key_only_warns(tmp_path: Path, fake_binaries) -> None:
    report = health.check_health(_settings(tmp_path, provider="gemini"))

    assert report["ok"] is True
    assert report["components"]["llm"]["ok"] is False
    assert report["components"]["llm"]["critical"] is False
