from collections.abc import Callable
from typing import Any

from core.domain.project import PROJECT_SCHEMA_VERSION

# Migrations are keyed by the source version and must return data already
# carrying the next schema_version. Pydantic fills fields added by later
# versions with their defaults, so old documents remain readable even before a
# dedicated migration exists.
ProjectMigration = Callable[[dict[str, Any]], dict[str, Any]]

_MIGRATIONS: dict[str, ProjectMigration] = {}


def _version_parts(version: str) -> tuple[int, int, int]:
    values = [0, 0, 0]
    for index, part in enumerate(version.split(".")[:3]):
        try:
            values[index] = int(part)
        except ValueError:
            values[index] = 0
    return values[0], values[1], values[2]


def migrate_project_data(data: dict[str, Any]) -> dict[str, Any]:
    """Normalize a project.json payload before Pydantic validates it."""
    version = str(data.get("schema_version") or "0.0.0")
    if _version_parts(version) > _version_parts(PROJECT_SCHEMA_VERSION):
        raise ValueError(
            f"project.json usa schema {version}, mais novo que o suportado "
            f"({PROJECT_SCHEMA_VERSION}). Atualize o OpenCut antes de abrir este projeto."
        )

    while version != PROJECT_SCHEMA_VERSION:
        migration = _MIGRATIONS.get(version)
        if migration is None:
            break
        data = migration(data)
        version = str(data.get("schema_version") or PROJECT_SCHEMA_VERSION)

    data["schema_version"] = PROJECT_SCHEMA_VERSION
    return data
