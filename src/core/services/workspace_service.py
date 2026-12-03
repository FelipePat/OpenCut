import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from core.domain.enums import InputType, ProjectStatus
from core.domain.project import Project, ProjectSettings, SourceAsset
from core.domain.project_schema import migrate_project_data
from core.utils.paths import ensure_dir, slugify


class WorkspaceService:
    def __init__(self, workspaces_dir: Path) -> None:
        self.workspaces_dir = workspaces_dir
        ensure_dir(self.workspaces_dir)

    def create_project(
        self,
        origin: str,
        input_type: InputType,
        settings: ProjectSettings | None = None,
        title_hint: str | None = None,
    ) -> Project:
        project_id = self._generate_project_id(origin=origin, title_hint=title_hint)
        workspace_dir = ensure_dir(self.workspaces_dir / project_id)
        self._ensure_workspace_layout(workspace_dir)

        project = Project(
            project_id=project_id,
            status=ProjectStatus.CREATED,
            workspace_dir=str(workspace_dir),
            source=SourceAsset(input_type=input_type, origin=origin),
            settings=settings or ProjectSettings(),
        )
        self.save_project(project)
        return project

    def save_project(self, project: Project) -> Path:
        project.touch()
        workspace_dir = Path(project.workspace_dir)
        ensure_dir(workspace_dir)
        project_path = workspace_dir / "project.json"
        project_path.write_text(
            json.dumps(project.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return project_path

    def load_project(self, project_ref: str) -> Project:
        project_path = self.resolve_project_path(project_ref)
        data = json.loads(project_path.read_text(encoding="utf-8"))
        return Project.model_validate(migrate_project_data(data))

    def resolve_project_path(self, project_ref: str) -> Path:
        candidate = Path(project_ref)
        if candidate.is_file() and candidate.name == "project.json":
            return candidate
        if candidate.is_dir() and (candidate / "project.json").exists():
            return candidate / "project.json"

        workspace_candidate = self.workspaces_dir / project_ref / "project.json"
        if workspace_candidate.exists():
            return workspace_candidate

        raise FileNotFoundError(f"Projeto não encontrado: {project_ref}")

    def resolve_workspace_project_path(self, project_ref: str) -> Path:
        """Resolve apenas projetos diretamente sob workspaces_dir (uso da web)."""
        project_path = self.resolve_project_path(project_ref).resolve()
        if project_path.parent.parent != self.workspaces_dir.resolve():
            raise FileNotFoundError(f"Projeto fora do diretório de workspaces: {project_ref}")
        return project_path

    def list_projects(self) -> list[Project]:
        projects: list[Project] = []
        if not self.workspaces_dir.exists():
            return projects
        for child in sorted(self.workspaces_dir.iterdir()):
            project_path = child / "project.json"
            if child.is_dir() and project_path.exists():
                try:
                    projects.append(self.load_project(str(child)))
                except Exception:
                    continue
        return projects

    def delete_project(self, project_ref: str) -> Path:
        """Remove um workspace somente quando ele está diretamente sob workspaces_dir."""
        project_path = self.resolve_project_path(project_ref)
        workspace_dir = project_path.parent.resolve()
        root = self.workspaces_dir.resolve()
        if workspace_dir == root or workspace_dir.parent != root:
            raise ValueError("Projeto fora do diretório de workspaces.")
        shutil.rmtree(workspace_dir)
        return workspace_dir

    def _ensure_workspace_layout(self, workspace_dir: Path) -> None:
        for rel in [
            "source",
            "transcripts",
            "analysis",
            "edits",
            "exports/9x16",
            "exports/16x9",
            "logs",
        ]:
            ensure_dir(workspace_dir / rel)

    def _generate_project_id(self, origin: str, title_hint: str | None) -> str:
        base = title_hint or origin
        slug = slugify(base)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        suffix = uuid4().hex[:6]
        return f"{slug}-{stamp}-{suffix}"
