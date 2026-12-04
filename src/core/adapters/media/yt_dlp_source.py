import json
import logging
from pathlib import Path
from typing import Any

from core.adapters.media.ffprobe import probe_media
from core.adapters.media.ytdlp_options import (
    build_ytdlp_options,
    without_subtitles,
)
from core.config import Settings, get_settings
from core.domain.enums import ProjectStatus
from core.domain.project import Project
from core.utils.paths import ensure_dir

logger = logging.getLogger(__name__)


class YtDlpSource:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def ingest(self, project: Project) -> Project:
        try:
            import yt_dlp  # type: ignore
        except Exception as exc:  # pragma: no cover - dependency missing
            raise RuntimeError(
                "yt-dlp não está instalado. Execute `uv sync` para instalar dependências."
            ) from exc

        workspace = Path(project.workspace_dir)
        source_dir = ensure_dir(workspace / "source")
        outtmpl = str(source_dir / "source.%(ext)s")
        url = project.source.origin

        info, downloaded = self._download(yt_dlp, url, outtmpl)

        video_path = Path(downloaded)
        if not video_path.exists():
            # yt-dlp may merge into mp4 with different name
            candidates = sorted(source_dir.glob("source.*"))
            media_candidates = [
                c
                for c in candidates
                if c.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov", ".m4v"}
            ]
            if not media_candidates:
                raise RuntimeError(
                    f"Download concluído, mas arquivo de mídia não encontrado em {source_dir}"
                )
            video_path = media_candidates[0]

        metadata_path = self._write_json(
            source_dir / "metadata.json", info, fallback={"error": "failed_to_serialize"}
        )

        subtitles = sorted(str(path.resolve()) for path in source_dir.glob("source*.vtt"))
        info_path = self._write_json(
            source_dir / "info.json",
            {
                "id": info.get("id") or project.source.video_id,
                "url": url,
                "titulo": info.get("title"),
                "canal": info.get("channel") or info.get("uploader"),
                "autor": info.get("uploader") or info.get("channel"),
                "autor_id": info.get("uploader_id"),
                "canal_id": info.get("channel_id"),
                "licenca": info.get("license"),
                "capitulos": info.get("chapters") or [],
                "duracao_segundos": (float(info["duration"]) if info.get("duration") else None),
                "video_path": str(video_path.resolve()),
                "legendas": subtitles,
                "thumbnail": info.get("thumbnail"),
            },
            fallback={"error": "failed_to_serialize_info"},
        )

        probe = probe_media(video_path)

        src = project.source
        src.video_id = info.get("id") or src.video_id
        src.local_video_path = str(video_path)
        src.title = src.title or info.get("title") or probe.title
        src.channel = info.get("channel") or info.get("uploader") or src.channel
        src.author = info.get("uploader") or info.get("channel") or src.author
        src.author_id = info.get("uploader_id") or src.author_id
        src.channel_id = info.get("channel_id") or src.channel_id
        src.license = info.get("license") or src.license
        chapters = info.get("chapters")
        if isinstance(chapters, list):
            src.chapters = [c for c in chapters if isinstance(c, dict)]
        raw_duration = info.get("duration")
        src.duration_s = float(raw_duration) if raw_duration is not None else probe.duration_s
        src.width = probe.width
        src.height = probe.height
        src.fps = probe.fps

        project.artifacts.metadata_json = str(metadata_path)
        project.artifacts.source_info_json = str(info_path)
        project.artifacts.source_subtitles = subtitles
        project.status = ProjectStatus.INGESTED
        project.touch()
        return project

    def _download(
        self,
        yt_dlp: Any,
        url: str,
        outtmpl: str,
    ) -> tuple[dict[str, Any], str]:
        with_subtitles = build_ytdlp_options(outtmpl, self.settings, subtitles=True)
        attempts: list[tuple[dict[str, Any], bool]] = []
        if self.settings.ytdlp_subtitles:
            attempts.append((with_subtitles, True))
        attempts.append((without_subtitles(with_subtitles), False))

        last_error: Exception | None = None
        for candidate_options, had_subtitles in attempts:
            try:
                with yt_dlp.YoutubeDL(candidate_options) as ydl:
                    info = ydl.extract_info(url, download=True)
                    if info is None:
                        raise RuntimeError("yt-dlp não retornou informações do vídeo.")
                    return info, ydl.prepare_filename(info)
            except Exception as exc:
                last_error = exc
                if had_subtitles:
                    logger.warning(
                        "Falha ao baixar com legendas (%s); repetindo sem legendas.", exc
                    )
                    continue
                raise RuntimeError(self._describe_error(exc)) from exc

        # pragma: no cover - apenas se a lista de tentativas ficar vazia
        raise RuntimeError(self._describe_error(last_error or RuntimeError("falha desconhecida")))

    @staticmethod
    def _write_json(path: Path, data: Any, *, fallback: dict[str, Any]) -> Path:
        try:
            content = json.dumps(data, ensure_ascii=False, indent=2, default=str)
        except Exception:
            content = json.dumps(fallback, ensure_ascii=False)
        try:
            path.write_text(content, encoding="utf-8")
        except Exception:
            path.write_text(json.dumps(fallback, ensure_ascii=False), encoding="utf-8")
        return path

    @staticmethod
    def _describe_error(exc: Exception) -> str:
        message = str(exc)
        lowered = message.lower()
        hints: list[str] = []
        if "429" in message or "too many requests" in lowered:
            hints.append(
                "YouTube limitou a requisição (429); aguarde ou configure "
                "OPENCUT_YTDLP_COOKIES ou OPENCUT_YTDLP_COOKIES_BROWSER."
            )
        if any(
            token in lowered for token in ("private", "sign in", "login", "age", "iniciar sessão")
        ):
            hints.append(
                "O vídeo pode exigir login/idade; configure OPENCUT_YTDLP_COOKIES "
                "ou OPENCUT_YTDLP_COOKIES_BROWSER."
            )
        if not hints:
            hints.append(
                "Verifique a URL, a conexão e OPENCUT_YTDLP_FORMAT; retries automáticos "
                "já foram tentados."
            )
        return f"Falha ao baixar vídeo com yt-dlp: {message}\nDicas: " + " ".join(hints)
