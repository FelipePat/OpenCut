from __future__ import annotations

from pathlib import Path
from typing import Any

from core.config import Settings
from core.utils.paths import resolve_ffmpeg

SUBTITLE_KEYS = {
    "writesubtitles",
    "writeautomaticsub",
    "subtitleslangs",
    "subtitlesformat",
}


def subtitle_languages(settings: Settings) -> list[str]:
    return [lang.strip() for lang in settings.ytdlp_sub_langs.split(",") if lang.strip()]


def build_ytdlp_options(
    outtmpl: str,
    settings: Settings,
    *,
    subtitles: bool,
) -> dict[str, Any]:
    """Monta opções do yt-dlp com suporte a cookies, ffmpeg e legendas."""
    options: dict[str, Any] = {
        "outtmpl": outtmpl,
        "format": settings.ytdlp_format,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": False,
        # reduz progresso/output intercalado no console; warnings NÃO silenciados
        "noprogress": True,
        "restrictfilenames": False,
        "windowsfilenames": True,
        "overwrites": True,
        "retries": settings.ytdlp_retries,
        "socket_timeout": settings.ytdlp_socket_timeout,
    }

    try:
        options["ffmpeg_location"] = resolve_ffmpeg()
    except FileNotFoundError:
        # yt-dlp ainda pode funcionar sem merge; o renderer avisará depois.
        pass

    if settings.ytdlp_cookies:
        options["cookiefile"] = str(Path(settings.ytdlp_cookies))
    if settings.ytdlp_cookies_browser:
        options["cookiesfrombrowser"] = (settings.ytdlp_cookies_browser,)

    if subtitles and settings.ytdlp_subtitles:
        options.update(
            {
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": subtitle_languages(settings),
                "subtitlesformat": "vtt",
            }
        )

    return options


def without_subtitles(options: dict[str, Any]) -> dict[str, Any]:
    """Remove apenas as opções de legenda para a segunda tentativa."""
    return {key: value for key, value in options.items() if key not in SUBTITLE_KEYS}
