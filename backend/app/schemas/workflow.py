"""Workflow request and response schemas."""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.core.config import MAX_DEBUG_RETRY_LIMIT
from app.schemas.enums import WorkflowState
from app.schemas.event import TestReportResponse
from app.schemas.task import AgentExecutionResponse


class WorkflowCreate(BaseModel):
    """Payload for creating a workflow record linked to an existing project."""

    max_retries: int = Field(default=MAX_DEBUG_RETRY_LIMIT, ge=0, le=MAX_DEBUG_RETRY_LIMIT)
    require_approval: bool = Field(default=False)


class WorkflowCreateRequest(BaseModel):
    """
    Request payload for POST /api/workflows.
    Supports either supplying a new natural-language project prompt (creates Project + Workspace + Workflow)
    or referencing an existing project_id.
    """

    project_id: Optional[str] = Field(default=None, min_length=1)
    name: Optional[str] = Field(default=None, max_length=120)
    prompt: Optional[str] = Field(default=None, max_length=4000)
    target_stack: str = Field(default="fastapi_sqlite", min_length=2, max_length=64)
    max_retries: int = Field(default=MAX_DEBUG_RETRY_LIMIT, ge=0, le=MAX_DEBUG_RETRY_LIMIT)
    require_approval: bool = Field(default=False)

    @model_validator(mode="after")
    def validate_project_or_prompt(self) -> "WorkflowCreateRequest":
        if self.project_id is not None:
            self.project_id = self.project_id.strip()
            if not self.project_id:
                raise ValueError("project_id cannot be empty whitespace.")
            return self

        if self.prompt is None or len(self.prompt.strip()) < 10:
            raise ValueError(
                "Either an existing project_id or a project prompt (min 10 non-whitespace characters) is required."
            )
        self.prompt = self.prompt.strip()
        if self.name is not None:
            cleaned_name = self.name.strip()
            if not cleaned_name:
                raise ValueError("Project name cannot be whitespace only.")
            self.name = cleaned_name
        else:
            # Derive readable name from prompt prefix when omitted
            snippet = self.prompt[:48].strip()
            self.name = f"{snippet}..." if len(self.prompt) > 48 else snippet
        return self


class WorkflowResponse(BaseModel):
    """Serialized workflow state record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    current_state: str
    status: str
    retry_count: int
    max_retries: int
    require_approval: bool = False
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class WorkflowStateUpdate(BaseModel):
    """Schema for validated workflow state updates."""

    current_state: WorkflowState
    status: Optional[str] = None
    retry_count: Optional[int] = Field(default=None, ge=0, le=MAX_DEBUG_RETRY_LIMIT)
    error_message: Optional[str] = None


class WorkflowStartResponse(BaseModel):
    """Acknowledgement returned when asynchronous workflow execution is scheduled."""

    workflow_id: str
    project_id: str
    status: str
    current_state: str
    accepted: bool
    message: str


class WorkflowCancelResponse(BaseModel):
    """Response returned when workflow cancellation is requested or executed."""

    workflow_id: str
    project_id: str
    status: str
    cancellation_requested: bool
    message: str


class WorkflowDetailResponse(WorkflowResponse):
    """Workflow response enriched with project details, execution history, tests, and counts."""

    project_name: str = ""
    project_description: str = ""
    target_stack: str = "fastapi_sqlite"
    task_count: int = 0
    artifact_count: int = 0
    event_count: int = 0
    test_report_count: int = 0
    recent_stages: List[str] = Field(default_factory=list)
    agent_executions: List[AgentExecutionResponse] = Field(default_factory=list)
    test_reports: List[TestReportResponse] = Field(default_factory=list)
