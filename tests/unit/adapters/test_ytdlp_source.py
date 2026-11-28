import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from core.adapters.media import yt_dlp_source as source_module
from core.adapters.media import ytdlp_options
from core.adapters.media.ffprobe import MediaMetadata
from core.adapters.media.ytdlp_options import build_ytdlp_options
from core.config import Settings
from core.domain.enums import InputType, ProjectStatus
from core.domain.project import Project, SourceAsset


def _project(tmp_path: Path) -> Project:
    return Project(
        project_id="p1",
        workspace_dir=str(tmp_path / "ws"),
        source=SourceAsset(
            input_type=InputType.YOUTUBE_URL,
            origin="https://www.youtube.com/watch?v=abc123",
        ),
    )


def _fake_ytdlp(
    calls: list[dict[str, Any]],
    *,
    fail_with_subtitles: bool = False,
    fail_message: str | None = None,
    write_vtt: bool = True,
) -> types.SimpleNamespace:
    class FakeYoutubeDL:
        def __init__(self, options: dict[str, Any]) -> None:
            self.options = options
            self.path = Path(str(options["outtmpl"]).replace("%(ext)s", "mp4"))

        def __enter__(self) -> "FakeYoutubeDL":
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def extract_info(self, url: str, download: bool = True) -> dict[str, Any]:
            calls.append(dict(self.options))
            if fail_message:
                raise RuntimeError(fail_message)
            if fail_with_subtitles and self.options.get("writesubtitles"):
                raise RuntimeError("HTTP Error 429: Too Many Requests")

            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_bytes(b"fake video")
            if write_vtt and self.options.get("writesubtitles"):
                (self.path.parent / "source.pt.vtt").write_text("WEBVTT\n", encoding="utf-8")
            return {
                "id": "abc123",
                "title": "Vídeo de teste",
                "channel": "Canal Teste",
                "uploader": "Canal Teste",
                "duration": 12.0,
                "thumbnail": "https://example.com/thumb.jpg",
            }

        def prepare_filename(self, info: dict[str, Any]) -> str:
            return str(self.path)

    return types.SimpleNamespace(YoutubeDL=FakeYoutubeDL)


@pytest.fixture(autouse=True)
def _stub_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ytdlp_options, "resolve_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(
        source_module,
        "probe_media",
        lambda path: MediaMetadata(duration_s=12.0, width=1920, height=1080, fps=30.0),
    )


def test_retries_without_subtitles_when_subtitle_download_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setitem(sys.modules, "yt_dlp", _fake_ytdlp(calls, fail_with_subtitles=True))

    project = source_module.YtDlpSource(settings=Settings()).ingest(_project(tmp_path))

    assert len(calls) == 2
    assert calls[0]["writesubtitles"] is True
    assert "writesubtitles" not in calls[1]
    assert project.status == ProjectStatus.INGESTED
    assert project.source.video_id == "abc123"
    assert project.source.channel == "Canal Teste"

    info_path = Path(project.artifacts.source_info_json or "")
    assert info_path.exists()
    info = json.loads(info_path.read_text(encoding="utf-8"))
    assert info["url"] == "https://www.youtube.com/watch?v=abc123"
    assert info["legendas"] == []
    assert Path(info["video_path"]).exists()


def test_keeps_subtitles_when_first_attempt_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setitem(sys.modules, "yt_dlp", _fake_ytdlp(calls))

    project = source_module.YtDlpSource(settings=Settings()).ingest(_project(tmp_path))

    assert len(calls) == 1
    assert calls[0]["writesubtitles"] is True
    vtt = tmp_path / "ws" / "source" / "source.pt.vtt"
    assert vtt.exists()
    assert project.artifacts.source_subtitles == [str(vtt.resolve())]

    info = json.loads(Path(project.artifacts.source_info_json or "").read_text(encoding="utf-8"))
    assert info["legendas"] == [str(vtt.resolve())]
    assert info["canal"] == "Canal Teste"


def test_both_attempts_fail_with_actionable_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setitem(
        sys.modules,
        "yt_dlp",
        _fake_ytdlp(calls, fail_message="HTTP Error 429: Too Many Requests"),
    )

    with pytest.raises(RuntimeError) as exc_info:
        source_module.YtDlpSource(settings=Settings()).ingest(_project(tmp_path))

    message = str(exc_info.value)
    assert "429" in message
    assert "OPENCUT_YTDLP_COOKIES" in message
    assert len(calls) == 2


def test_subtitles_disabled_uses_single_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setenv("OPENCUT_YTDLP_SUBTITLES", "false")
    monkeypatch.setitem(
        sys.modules,
        "yt_dlp",
        _fake_ytdlp(calls, fail_message="HTTP Error 429: Too Many Requests"),
    )

    with pytest.raises(RuntimeError):
        source_module.YtDlpSource(settings=Settings()).ingest(_project(tmp_path))

    assert len(calls) == 1
    assert "writesubtitles" not in calls[0]


def test_options_builder_includes_cookies_and_subtitle_languages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENCUT_YTDLP_COOKIES", "cookies.txt")
    monkeypatch.setenv("OPENCUT_YTDLP_COOKIES_BROWSER", "edge")
    monkeypatch.setenv("OPENCUT_YTDLP_SUB_LANGS", "pt, pt-BR")

    options = build_ytdlp_options("out.%(ext)s", Settings(), subtitles=True)

    assert options["cookiefile"] == "cookies.txt"
    assert options["cookiesfrombrowser"] == ("edge",)
    assert options["subtitleslangs"] == ["pt", "pt-BR"]
    assert options["subtitlesformat"] == "vtt"
    assert options["format"] == ("bestvideo[height<=1080]+bestaudio/best[height<=1080]/best")
    assert options["ffmpeg_location"] == "ffmpeg"
