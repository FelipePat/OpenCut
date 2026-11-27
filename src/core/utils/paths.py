import re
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
