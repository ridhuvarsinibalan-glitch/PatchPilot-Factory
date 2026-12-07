"""SQLAlchemy ORM models for PatchPilot Factory."""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    """Return string UUIDv4 identifier."""
    return str(uuid.uuid4())


class Project(Base):
    """Top-level software generation project with isolated physical workspace."""

    __tablename__ = "projects"

    id = Column(String(36), primary_key=True, default=new_uuid)
    name = Column(String(120), nullable=False)
    prompt = Column(Text, nullable=False)
    target_stack = Column(String(64), nullable=False, default="fastapi_sqlite")
    status = Column(String(40), nullable=False, default="CREATED", index=True)
    workspace_path = Column(String(512), nullable=False, unique=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    workflows = relationship(
        "Workflow",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Workflow.created_at",
    )
    tasks = relationship(
        "Task",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Task.order_index",
    )
    agent_executions = relationship(
        "AgentExecution",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AgentExecution.started_at",
    )
    artifacts = relationship(
        "Artifact",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Artifact.created_at",
    )
    events = relationship(
        "Event",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Event.id",
    )
    tool_logs = relationship(
        "ToolLog",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ToolLog.created_at",
    )
    test_reports = relationship(
        "TestReport",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TestReport.run_number",
    )
    approvals = relationship(
        "ApprovalRecord",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ApprovalRecord.created_at",
    )

    __table_args__ = (
        CheckConstraint("length(trim(name)) >= 1", name="ck_projects_name_nonempty"),
        CheckConstraint("length(trim(prompt)) >= 10", name="ck_projects_prompt_min_len"),
        Index("ix_projects_created_at", "created_at"),
    )


class Workflow(Base):
    """State-machine execution instance associated with a project."""

    __tablename__ = "workflows"

    id = Column(String(36), primary_key=True, default=new_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    current_state = Column(String(40), nullable=False, default="CREATED", index=True)
    status = Column(String(40), nullable=False, default="CREATED", index=True)
    retry_count = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=3)
    require_approval = Column(Boolean, nullable=False, default=False)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project = relationship("Project", back_populates="workflows")
    tasks = relationship(
        "Task",
        back_populates="workflow",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Task.order_index",
    )
    agent_executions = relationship(
        "AgentExecution",
        back_populates="workflow",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    artifacts = relationship(
        "Artifact",
        back_populates="workflow",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    events = relationship(
        "Event",
        back_populates="workflow",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Event.id",
    )
    test_reports = relationship(
        "TestReport",
        back_populates="workflow",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TestReport.run_number",
    )
    approvals = relationship(
        "ApprovalRecord",
        back_populates="workflow",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        CheckConstraint("retry_count >= 0", name="ck_workflows_retry_nonneg"),
        CheckConstraint("max_retries >= 0", name="ck_workflows_max_retries_nonneg"),
        Index("ix_workflows_project_created", "project_id", "created_at"),
    )


class Task(Base):
    """Discrete SDLC stage task assigned to a specialized agent."""

    __tablename__ = "tasks"

    id = Column(String(36), primary_key=True, default=new_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_id = Column(
        String(36),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    assigned_agent = Column(String(64), nullable=False, index=True)
    stage = Column(String(40), nullable=False, index=True)
    status = Column(String(40), nullable=False, default="PENDING", index=True)
    order_index = Column(Integer, nullable=False, default=0)
    retry_attempt = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project = relationship("Project", back_populates="tasks")
    workflow = relationship("Workflow", back_populates="tasks")
    executions = relationship(
        "AgentExecution",
        back_populates="task",
        passive_deletes=True,
    )

    __table_args__ = (
        CheckConstraint("order_index >= 0", name="ck_tasks_order_nonneg"),
        CheckConstraint("retry_attempt >= 0", name="ck_tasks_retry_nonneg"),
        Index("ix_tasks_project_workflow_order", "project_id", "workflow_id", "order_index"),
    )


class AgentExecution(Base):
    """Execution telemetry and timing record for a single specialized agent invocation."""

    __tablename__ = "agent_executions"

    id = Column(String(36), primary_key=True, default=new_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_id = Column(
        String(36),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task_id = Column(
        String(36),
        ForeignKey("tasks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    agent_name = Column(String(64), nullable=False, index=True)
    stage = Column(String(40), nullable=False, index=True)
    status = Column(String(40), nullable=False, default="RUNNING", index=True)
    input_summary = Column(Text, nullable=True)
    output_summary = Column(Text, nullable=True)
    token_usage = Column(Integer, nullable=False, default=0)
    duration_seconds = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    project = relationship("Project", back_populates="agent_executions")
    workflow = relationship("Workflow", back_populates="agent_executions")
    task = relationship("Task", back_populates="executions")

    __table_args__ = (
        CheckConstraint("token_usage >= 0", name="ck_agent_exec_tokens_nonneg"),
        Index("ix_agent_exec_project_stage", "project_id", "stage"),
    )


class Artifact(Base):
    """Validated structured JSON output produced by an SDLC stage (not raw code blobs)."""

    __tablename__ = "artifacts"

    id = Column(String(36), primary_key=True, default=new_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_id = Column(
        String(36),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    task_id = Column(
        String(36),
        ForeignKey("tasks.id", ondelete="SET NULL"),
        nullable=True,
    )
    stage = Column(String(40), nullable=False, index=True)
    artifact_type = Column(String(80), nullable=False, index=True)
    version = Column(Integer, nullable=False, default=1)
    file_path = Column(String(512), nullable=False)
    content_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("Project", back_populates="artifacts")
    workflow = relationship("Workflow", back_populates="artifacts")

    __table_args__ = (
        UniqueConstraint("project_id", "stage", "version", name="uq_artifacts_project_stage_version"),
        CheckConstraint("version >= 1", name="ck_artifacts_version_pos"),
        Index("ix_artifacts_project_stage", "project_id", "stage"),
    )


class Event(Base):
    """Ordered audit and SSE-replayable event record scoped to a project/workflow."""

    __tablename__ = "events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_uuid = Column(String(36), nullable=False, unique=True, default=new_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_id = Column(
        String(36),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    event_type = Column(String(64), nullable=False, index=True)
    level = Column(String(20), nullable=False, default="INFO")
    source = Column(String(64), nullable=False, default="orchestrator")
    message = Column(Text, nullable=False)
    payload_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("Project", back_populates="events")
    workflow = relationship("Workflow", back_populates="events")

    __table_args__ = (
        Index("ix_events_project_id_seq", "project_id", "id"),
        Index("ix_events_workflow_id_seq", "workflow_id", "id"),
    )


class ToolLog(Base):
    """Audit log of every tool invocation and RBAC decision inside a project workspace."""

    __tablename__ = "tool_logs"

    id = Column(String(36), primary_key=True, default=new_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_id = Column(
        String(36),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    agent_name = Column(String(64), nullable=False, index=True)
    tool_name = Column(String(64), nullable=False, index=True)
    arguments_json = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, index=True)
    result_summary = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("Project", back_populates="tool_logs")

    __table_args__ = (Index("ix_tool_logs_project_created", "project_id", "created_at"),)


class TestReport(Base):
    """Preserved history of real test runner executions for a workflow."""

    __test__ = False
    __tablename__ = "test_reports"

    id = Column(String(36), primary_key=True, default=new_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_id = Column(
        String(36),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    run_number = Column(Integer, nullable=False, default=1)
    success = Column(Boolean, nullable=False, default=False)
    exit_code = Column(Integer, nullable=False)
    total_tests = Column(Integer, nullable=False, default=0)
    passed_tests = Column(Integer, nullable=False, default=0)
    failed_tests = Column(Integer, nullable=False, default=0)
    duration_seconds = Column(Float, nullable=False, default=0.0)
    failures_json = Column(Text, nullable=True)
    raw_output = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("Project", back_populates="test_reports")
    workflow = relationship("Workflow", back_populates="test_reports")

    __table_args__ = (
        UniqueConstraint("workflow_id", "run_number", name="uq_test_reports_workflow_run"),
        CheckConstraint("run_number >= 1", name="ck_test_reports_run_pos"),
        CheckConstraint("total_tests >= 0 AND passed_tests >= 0 AND failed_tests >= 0", name="ck_test_reports_counts_nonneg"),
    )


class ApprovalRecord(Base):
    """Optional approval gate record with SHA-256 payload integrity checksum."""

    __tablename__ = "approvals"

    id = Column(String(36), primary_key=True, default=new_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_id = Column(
        String(36),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage = Column(String(40), nullable=False)
    action_type = Column(String(80), nullable=False)
    requested_by = Column(String(64), nullable=False, default="ORCHESTRATOR")
    reason = Column(Text, nullable=True)
    payload_json = Column(Text, nullable=False)
    payload_hash = Column(String(64), nullable=False)
    status = Column(String(30), nullable=False, default="PENDING", index=True)
    decision_note = Column(Text, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    project = relationship("Project", back_populates="approvals")
    workflow = relationship("Workflow", back_populates="approvals")

    __table_args__ = (Index("ix_approvals_project_status", "project_id", "status"),)
