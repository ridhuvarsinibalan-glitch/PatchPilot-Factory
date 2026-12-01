"""Project request and response schemas."""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProjectCreate(BaseModel):
    """Request payload for creating a new software factory project."""

    name: str = Field(..., min_length=1, max_length=120, description="Human-readable project title")
    prompt: str = Field(
        ...,
        min_length=10,
        max_length=4000,
        description="Natural-language specification of the target application",
    )
    target_stack: str = Field(
        default="fastapi_sqlite",
        min_length=2,
        max_length=64,
        description="Target stack preset for code generation",
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Project name cannot be empty or whitespace only.")
        return cleaned

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise ValueError("Project prompt must contain at least 10 non-whitespace characters.")
        return cleaned


class ProjectUpdate(BaseModel):
    """Partial update schema for project metadata."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    status: Optional[str] = Field(default=None, min_length=1, max_length=40)
    error_message: Optional[str] = None

    @field_validator("name")
    @classmethod
    def validate_optional_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Project name cannot be whitespace only.")
        return cleaned


class ProjectResponse(BaseModel):
    """Serialized project representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    prompt: str
    target_stack: str
    status: str
    workspace_path: str
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    """Paginated list of projects."""

    items: List[ProjectResponse]
    total: int


class ProjectStatsResponse(BaseModel):
    """Aggregate factory metrics backed by real SQLite counts."""

    total_projects: int
    active_workflows: int
    completed_workflows: int
    failed_workflows: int
