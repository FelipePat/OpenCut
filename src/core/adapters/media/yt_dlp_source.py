import json
from pathlib import Path
from typing import Any

from core.adapters.media.ffprobe import probe_media
from core.domain.enums import ProjectStatus
from core.domain.project import Project
from core.utils.paths import ensure_dir


class YtDlpSource:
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

        ydl_opts: dict[str, Any] = {
            "outtmpl": outtmpl,
            "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "restrictfilenames": False,
            "windowsfilenames": True,
            "overwrites": True,
        }

        url = project.source.origin
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if info is None:
                    raise RuntimeError("yt-dlp não retornou informações do vídeo.")
                downloaded = ydl.prepare_filename(info)
        except Exception as exc:
            raise RuntimeError(f"Falha ao baixar vídeo com yt-dlp: {exc}") from exc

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

        # Save raw metadata
        metadata_path = source_dir / "metadata.json"
        try:
            metadata_path.write_text(
                json.dumps(info, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
            )
        except Exception:
            # metadata is useful but should not block ingest
            metadata_path.write_text(
                json.dumps({"error": "failed_to_serialize"}, ensure_ascii=False), encoding="utf-8"
            )

        # Probe technical metadata with ffprobe
        probe = probe_media(video_path)

        src = project.source
        src.video_id = info.get("id") or src.video_id
        src.local_video_path = str(video_path)
        src.title = info.get("title") or probe.title or src.title
        src.channel = info.get("channel") or info.get("uploader") or src.channel
        src.duration_s = float(info.get("duration")) if info.get("duration") else probe.duration_s
        src.width = probe.width
        src.height = probe.height
        src.fps = probe.fps

        project.artifacts.metadata_json = str(metadata_path)
        project.status = ProjectStatus.INGESTED
        project.touch()
        return project
