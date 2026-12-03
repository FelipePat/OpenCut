import json
import shutil
from pathlib import Path

from core.adapters.media.ffprobe import probe_media
from core.domain.enums import ProjectStatus
from core.domain.project import Project
from core.utils.paths import ensure_dir


class LocalFileSource:
    def ingest(self, project: Project) -> Project:
        origin = Path(project.source.origin).expanduser().resolve()
        if not origin.exists() or not origin.is_file():
            raise FileNotFoundError(f"Arquivo local não encontrado: {origin}")

        workspace = Path(project.workspace_dir)
        source_dir = ensure_dir(workspace / "source")

        dest = source_dir / f"source{origin.suffix.lower()}"
        if origin.resolve() != dest.resolve():
            # Prefer hardlink to avoid large copies; fall back to copy.
            if dest.exists():
                dest.unlink()
            try:
                import os

                os.link(str(origin), str(dest))
            except Exception:
                shutil.copy2(str(origin), str(dest))

        probe = probe_media(dest)

        metadata_path = source_dir / "metadata.json"
        metadata = {
            "origin": str(origin),
            "file_name": origin.name,
            "probe": probe.__dict__,
        }
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        src = project.source
        src.local_video_path = str(dest)
        src.title = src.title or probe.title or origin.stem
        src.duration_s = probe.duration_s
        src.width = probe.width
        src.height = probe.height
        src.fps = probe.fps

        project.artifacts.metadata_json = str(metadata_path)
        project.status = ProjectStatus.INGESTED
        project.touch()
        return project
