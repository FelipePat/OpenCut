from typing import Protocol

from core.domain.project import Project


class Transcriber(Protocol):
    def transcribe(self, project: Project) -> Project:
        """Generate transcript artifacts and update project."""
        ...
