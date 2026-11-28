import re
import shutil
from pathlib import Path


def slugify(value: str, max_length: int = 60) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^\w\s-]", "", value, flags=re.UNICODE)
    value = re.sub(r"[\s_-]+", "-", value)
    value = value.strip("-")
    if not value:
        return "project"
    return value[:max_length].strip("-") or "project"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_ffmpeg() -> str:
    """Localiza o ffmpeg no PATH ou no layout padrão do WinGet no Windows."""
    path = shutil.which("ffmpeg")
    if path:
        return path
    candidates = list(
        Path.home().glob("AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/**/ffmpeg.exe")
    )
    if candidates:
        return str(candidates[0])
    raise FileNotFoundError("ffmpeg não encontrado. Instale FFmpeg e garanta que esteja no PATH.")
