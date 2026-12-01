"""Workspace lifecycle and path isolation management for generated projects."""

from pathlib import Path
from typing import List
from app.core.config import settings
from app.core.exceptions import ResourceNotFoundError, WorkspaceSecurityError


class WorkspaceService:
    """Manages per-project filesystem workspaces and strict path containment."""

    def __init__(self, workspaces_root: Path | None = None):
        self.workspaces_root = (workspaces_root or settings.workspaces_dir).resolve()
        self.workspaces_root.mkdir(parents=True, exist_ok=True)

    def get_project_workspace(self, project_id: str) -> Path:
        """Return validated project workspace root path without allowing traversal in project_id."""
        if not project_id or any(sep in project_id for sep in ("/", "\\", "..", "\0")):
            raise WorkspaceSecurityError("Invalid project identifier for workspace access.")
        candidate = (self.workspaces_root / project_id).resolve()
        try:
            candidate.relative_to(self.workspaces_root)
        except ValueError as exc:
            raise WorkspaceSecurityError("Project workspace escaped root boundary.") from exc
        return candidate

    def initialize_workspace(self, project_id: str) -> Path:
        """Create isolated physical workspace directory and .patchpilot metadata folder."""
        workspace_path = self.get_project_workspace(project_id)
        workspace_path.mkdir(parents=True, exist_ok=True)
        (workspace_path / ".patchpilot").mkdir(parents=True, exist_ok=True)
        return workspace_path

    def resolve_safe_path(self, project_id: str, relative_path: str) -> Path:
        """Resolve a relative path strictly inside the target project's workspace."""
        if "\0" in relative_path:
            raise WorkspaceSecurityError("Null bytes are prohibited in file paths.")

        raw_path = Path(relative_path)
        if raw_path.is_absolute() or raw_path.drive:
            raise WorkspaceSecurityError(f"Absolute paths are prohibited: '{relative_path}'.")

        workspace_root = self.get_project_workspace(project_id)
        if not workspace_root.exists():
            raise ResourceNotFoundError("ProjectWorkspace", project_id)

        target_path = (workspace_root / relative_path).resolve()
        try:
            target_path.relative_to(workspace_root)
        except ValueError as exc:
            raise WorkspaceSecurityError(
                f"Path traversal attempt blocked: '{relative_path}' resolves outside project workspace."
            ) from exc
        return target_path

    def list_project_files(self, project_id: str, include_internal: bool = False) -> List[str]:
        """List relative POSIX paths of all files inside a project workspace."""
        workspace_root = self.get_project_workspace(project_id)
        if not workspace_root.exists():
            raise ResourceNotFoundError("ProjectWorkspace", project_id)

        files: List[str] = []
        for path in sorted(workspace_root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(workspace_root)
            if not include_internal and rel.parts and rel.parts[0] == ".patchpilot":
                continue
            files.append(rel.as_posix())
        return files

    def read_project_file(self, project_id: str, relative_path: str) -> str:
        """Safely read UTF-8 file content from a project workspace."""
        target = self.resolve_safe_path(project_id, relative_path)
        if not target.exists() or not target.is_file():
            raise ResourceNotFoundError("WorkspaceFile", relative_path)
        return target.read_text(encoding="utf-8")
