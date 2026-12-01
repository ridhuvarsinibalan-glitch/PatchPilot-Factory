"""Artifact persistence schemas."""

from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field


class ArtifactCreate(BaseModel):
    """Schema for persisting a validated SDLC stage artifact."""

    workflow_id: Optional[str] = None
    task_id: Optional[str] = None
    stage: str = Field(..., min_length=1, max_length=40)
    artifact_type: str = Field(..., min_length=1, max_length=80)
    file_path: str = Field(..., min_length=1, max_length=512)
    content: Dict[str, Any]


class ArtifactResponse(BaseModel):
    """Artifact summary record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    workflow_id: Optional[str] = None
    task_id: Optional[str] = None
    stage: str
    artifact_type: str
    version: int
    file_path: str
    created_at: datetime


class ArtifactDetailResponse(ArtifactResponse):
    """Artifact record including deserialized structured JSON content."""

    content: Dict[str, Any]
