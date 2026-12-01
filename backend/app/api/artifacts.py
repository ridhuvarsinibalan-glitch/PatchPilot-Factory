"""Project-scoped structured artifact persistence and retrieval endpoints."""

import json
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.repository import ArtifactRepository
from app.database.session import get_db
from app.schemas.artifact import (
    ArtifactCreate,
    ArtifactDetailResponse,
    ArtifactResponse,
)

router = APIRouter(prefix="/api/projects/{project_id}/artifacts", tags=["Artifacts"])


@router.post("", response_model=ArtifactDetailResponse, status_code=status.HTTP_201_CREATED)
def create_artifact(
    project_id: str,
    payload: ArtifactCreate,
    db: Session = Depends(get_db),
) -> ArtifactDetailResponse:
    """Persist a structured JSON artifact linked strictly to the specified project."""
    artifact = ArtifactRepository(db).create(
        project_id=project_id,
        workflow_id=payload.workflow_id,
        task_id=payload.task_id,
        stage=payload.stage,
        artifact_type=payload.artifact_type,
        file_path=payload.file_path,
        content=payload.content,
    )
    summary = ArtifactResponse.model_validate(artifact)
    return ArtifactDetailResponse(**summary.model_dump(), content=json.loads(artifact.content_json))


@router.get("", response_model=List[ArtifactResponse])
def list_artifacts(
    project_id: str,
    stage: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[ArtifactResponse]:
    """List stage artifacts scoped strictly to the specified project."""
    artifacts = ArtifactRepository(db).list_by_project(project_id=project_id, stage=stage)
    return [ArtifactResponse.model_validate(a) for a in artifacts]


@router.get("/{stage}", response_model=ArtifactDetailResponse)
def get_stage_artifact(
    project_id: str,
    stage: str,
    db: Session = Depends(get_db),
) -> ArtifactDetailResponse:
    """Retrieve the latest version of a structured artifact for a project stage."""
    artifact = ArtifactRepository(db).get_latest_for_stage(project_id=project_id, stage=stage)
    summary = ArtifactResponse.model_validate(artifact)
    return ArtifactDetailResponse(**summary.model_dump(), content=json.loads(artifact.content_json))
