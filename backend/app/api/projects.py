"""Project management and isolated workspace inspection endpoints."""

import uuid
from typing import Dict, List
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_workspace_service
from app.database.repository import EventRepository, ProjectRepository
from app.database.session import get_db
from app.schemas.project import (
    ProjectCreate,
    ProjectListResponse,
    ProjectResponse,
    ProjectStatsResponse,
    ProjectUpdate,
)
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/api/projects", tags=["Projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    workspace_service: WorkspaceService = Depends(get_workspace_service),
) -> ProjectResponse:
    """Create a new project record, initialize its isolated workspace, and log initial event."""
    project_id = str(uuid.uuid4())
    workspace_path = workspace_service.initialize_workspace(project_id)

    repo = ProjectRepository(db)
    project = repo.create(
        project_id=project_id,
        name=payload.name,
        prompt=payload.prompt,
        target_stack=payload.target_stack,
        workspace_path=str(workspace_path),
    )

    EventRepository(db).create_event(
        project_id=project.id,
        event_type="project_created",
        source="api",
        message=f"Project '{project.name}' created with isolated workspace.",
        payload={"target_stack": project.target_stack},
    )
    return ProjectResponse.model_validate(project)


@router.get("", response_model=ProjectListResponse)
def list_projects(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> ProjectListResponse:
    """Return paginated project history."""
    items, total = ProjectRepository(db).list(skip=skip, limit=limit)
    return ProjectListResponse(
        items=[ProjectResponse.model_validate(item) for item in items],
        total=total,
    )


@router.get("/stats", response_model=ProjectStatsResponse)
def get_project_stats(db: Session = Depends(get_db)) -> ProjectStatsResponse:
    """Return aggregate statistics backed by SQLite counts."""
    stats = ProjectRepository(db).get_stats()
    return ProjectStatsResponse(**stats)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: str, db: Session = Depends(get_db)) -> ProjectResponse:
    """Retrieve metadata for a single project."""
    project = ProjectRepository(db).get(project_id)
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Update project metadata fields."""
    project = ProjectRepository(db).update(
        project_id=project_id,
        name=payload.name,
        status=payload.status,
        error_message=payload.error_message,
    )
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)) -> Dict[str, object]:
    """Delete a project and cascade delete associated database records."""
    ProjectRepository(db).delete(project_id)
    return {"deleted": True, "project_id": project_id}


@router.get("/{project_id}/files")
def list_project_files(
    project_id: str,
    include_internal: bool = Query(default=False),
    db: Session = Depends(get_db),
    workspace_service: WorkspaceService = Depends(get_workspace_service),
) -> Dict[str, object]:
    """List files inside a project's isolated workspace."""
    ProjectRepository(db).get(project_id)
    files: List[str] = workspace_service.list_project_files(
        project_id, include_internal=include_internal
    )
    return {"project_id": project_id, "files": files, "total": len(files)}


@router.get("/{project_id}/files/content")
def read_project_file(
    project_id: str,
    path: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    workspace_service: WorkspaceService = Depends(get_workspace_service),
) -> Dict[str, str]:
    """Read a workspace file safely with path traversal enforcement."""
    ProjectRepository(db).get(project_id)
    content = workspace_service.read_project_file(project_id, path)
    return {"project_id": project_id, "path": path, "content": content}
