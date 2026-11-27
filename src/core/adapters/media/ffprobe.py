import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.utils.subprocess_runner import run_command


@dataclass
class MediaMetadata:
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    codec_name: str | None = None
    audio_codec: str | None = None
    title: str | None = None


def _resolve_ffprobe() -> str:
    path = shutil.which("ffprobe")
    if path:
        return path
    # Common winget location fallback on Windows
    candidates = list(
        Path.home().glob("AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/**/ffprobe.exe")
    )
    if candidates:
        return str(candidates[0])
    raise FileNotFoundError(
        "ffprobe não encontrado. Instale FFmpeg e garanta que ffprobe esteja no PATH."
    )


def _parse_fps(value: str | None) -> float | None:
    if not value or value == "0/0":
        return None
    if "/" in value:
        num_s, den_s = value.split("/", 1)
        try:
            num, den = float(num_s), float(den_s)
            if den == 0:
                return None
            return round(num / den, 3)
        except ValueError:
            return None
    try:
        return float(value)
    except ValueError:
        return None


def probe_media(path: Path) -> MediaMetadata:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de mídia não encontrado: {path}")

    ffprobe = _resolve_ffprobe()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    result = run_command(cmd)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe falhou: {result.stderr.strip() or result.stdout.strip()}")

    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Saída inválida do ffprobe: {exc}") from exc

    streams = payload.get("streams", []) or []
    fmt = payload.get("format", {}) or {}

    video: dict[str, Any] = next(
        (s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), {}
    )
    audio: dict[str, Any] = next(
        (s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"), {}
    )

    duration = fmt.get("duration")
    try:
        duration_s = float(duration) if duration is not None else None
    except (TypeError, ValueError):
        duration_s = None
    if duration_s is None and video.get("duration"):
        try:
            duration_s = float(video["duration"])
        except (TypeError, ValueError):
            duration_s = None

    width = video.get("width")
    height = video.get("height")
    fps = _parse_fps(video.get("avg_frame_rate") or video.get("r_frame_rate"))
    tags = {**(fmt.get("tags") or {}), **(video.get("tags") or {})}
    title = tags.get("title") or tags.get("TITLE")

    return MediaMetadata(
        duration_s=duration_s,
        width=int(width)
        if isinstance(width, int) or (isinstance(width, str) and width.isdigit())
        else None,
        height=int(height)
        if isinstance(height, int) or (isinstance(height, str) and height.isdigit())
        else None,
        fps=fps,
        codec_name=video.get("codec_name"),
        audio_codec=audio.get("codec_name"),
        title=title,
    )
