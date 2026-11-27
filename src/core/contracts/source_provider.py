from typing import Protocol

from core.domain.project import Project


class SourceProvider(Protocol):
    def ingest(self, project: Project) -> Project:
        """Resolve source media into workspace, update project.source/artifacts, return project."""
        ...
