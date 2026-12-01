"""Task and agent execution record schemas."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.enums import AgentRole, TaskStatus


class TaskCreate(BaseModel):
    """Schema for creating a stage task within a workflow."""

    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    assigned_agent: AgentRole
    stage: str = Field(..., min_length=1, max_length=40)
    order_index: int = Field(default=0, ge=0)
    retry_attempt: int = Field(default=0, ge=0)


class TaskUpdate(BaseModel):
    """Schema for updating task execution state."""

    status: TaskStatus
    error_message: Optional[str] = None


class TaskResponse(BaseModel):
    """Serialized task record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    workflow_id: str
    title: str
    description: Optional[str] = None
    assigned_agent: str
    stage: str
    status: str
    order_index: int
    retry_attempt: int
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class AgentExecutionCreate(BaseModel):
    """Schema for recording an agent execution invocation."""

    task_id: Optional[str] = None
    agent_name: AgentRole
    stage: str = Field(..., min_length=1, max_length=40)
    input_summary: Optional[str] = None


class AgentExecutionResponse(BaseModel):
    """Serialized agent execution telemetry record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    workflow_id: str
    task_id: Optional[str] = None
    agent_name: str
    stage: str
    status: str
    input_summary: Optional[str] = None
    output_summary: Optional[str] = None
    token_usage: int
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
