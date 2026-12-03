from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException, UploadFile

ALLOWED_VIDEO_EXTENSIONS = {
    ".avi",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".ts",
    ".webm",
}
CHUNK_SIZE = 1024 * 1024


def validate_source_url(value: str) -> str:
    clean = value.strip()
    parsed = urlparse(clean)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=400,
            detail="URL inválida. Informe um link http(s) direto, sem Markdown.",
        )
    return clean


def validate_upload_filename(filename: str | None) -> tuple[str, str]:
    name = (filename or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Arquivo sem nome.")
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_VIDEO_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_VIDEO_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Formato não suportado ({suffix or 'sem extensão'}). Use: {allowed}.",
        )
    return name, suffix


def copy_upload_limited(upload: UploadFile, target: Path, max_bytes: int) -> int:
    """Copia o upload em blocos, abortando com 413 sem deixar arquivo parcial."""
    target.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    try:
        with target.open("wb") as handle:
            while True:
                chunk = upload.file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Arquivo excede o limite de {max_bytes // (1024 * 1024)} MB.",
                    )
                handle.write(chunk)
        if total == 0:
            raise HTTPException(status_code=400, detail="Arquivo vazio.")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return total
