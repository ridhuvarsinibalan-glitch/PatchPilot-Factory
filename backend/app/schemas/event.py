"""Event, ToolLog, TestReport, and Approval schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.enums import ApprovalStatus, EventLevel, ToolLogStatus


class EventCreate(BaseModel):
    """Schema for persisting a workflow or project audit event."""

    workflow_id: Optional[str] = None
    event_type: str = Field(..., min_length=1, max_length=64)
    level: EventLevel = EventLevel.INFO
    source: str = Field(default="orchestrator", min_length=1, max_length=64)
    message: str = Field(..., min_length=1)
    payload: Optional[Dict[str, Any]] = None


class EventResponse(BaseModel):
    """Serialized ordered event record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_uuid: str
    project_id: str
    workflow_id: Optional[str] = None
    event_type: str
    level: str
    source: str
    message: str
    payload: Optional[Dict[str, Any]] = None
    created_at: datetime


class ToolLogCreate(BaseModel):
    """Schema for logging a tool invocation and its RBAC outcome."""

    workflow_id: Optional[str] = None
    agent_name: str = Field(..., min_length=1, max_length=64)
    tool_name: str = Field(..., min_length=1, max_length=64)
    arguments: Dict[str, Any]
    status: ToolLogStatus
    result_summary: Optional[str] = None
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = Field(default=None, ge=0.0)


class ToolLogResponse(BaseModel):
    """Serialized tool execution log record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    workflow_id: Optional[str] = None
    agent_name: str
    tool_name: str
    arguments_json: str
    status: str
    result_summary: Optional[str] = None
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = None
    created_at: datetime


class TestReportCreate(BaseModel):
    """Schema for recording an actual subprocess test execution report."""

    run_number: int = Field(..., ge=1)
    success: bool
    exit_code: int
    total_tests: int = Field(..., ge=0)
    passed_tests: int = Field(..., ge=0)
    failed_tests: int = Field(..., ge=0)
    duration_seconds: float = Field(..., ge=0.0)
    failures: List[Dict[str, Any]] = Field(default_factory=list)
    raw_output: str


class TestReportResponse(BaseModel):
    """Serialized test execution report record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    workflow_id: str
    run_number: int
    success: bool
    exit_code: int
    total_tests: int
    passed_tests: int
    failed_tests: int
    duration_seconds: float
    failures_json: Optional[str] = None
    raw_output: str
    created_at: datetime


class ApprovalCreate(BaseModel):
    """Schema for creating a persisted approval request."""

    stage: str = Field(..., min_length=1, max_length=40)
    action_type: str = Field(..., min_length=1, max_length=80)
    requested_by: str = Field(default="ORCHESTRATOR", min_length=1, max_length=64)
    reason: Optional[str] = Field(default=None, max_length=1000)
    payload: Dict[str, Any]
    ttl_seconds: int = Field(default=900, ge=1, le=86400)


class ApprovalDecisionRequest(BaseModel):
    """Payload for approving or rejecting an approval gate."""

    decision_note: Optional[str] = Field(default=None, max_length=1000)
    expected_payload_hash: Optional[str] = Field(default=None, min_length=64, max_length=64)
    workflow_id: Optional[str] = Field(default=None, min_length=1)


class ApprovalResponse(BaseModel):
    """Serialized approval record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    workflow_id: str
    stage: str
    action_type: str
    requested_by: str = "ORCHESTRATOR"
    reason: Optional[str] = None
    payload_json: str
    payload_hash: str
    status: ApprovalStatus | str
    decision_note: Optional[str] = None
    expires_at: Optional[datetime] = None
    created_at: datetime
    resolved_at: Optional[datetime] = None
