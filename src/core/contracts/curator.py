from typing import Protocol

from core.domain.project import Project


class Curator(Protocol):
    def curate(self, project: Project) -> Project:
        """Generate viral clip candidates and update project."""
        ...
