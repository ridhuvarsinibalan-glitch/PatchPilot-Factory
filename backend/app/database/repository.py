"""Data access repository layer with strict per-project isolation."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from typing import Dict, List, Optional, Tuple
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.database.models import (
    AgentExecution,
    ApprovalRecord,
    Artifact,
    Event,
    Project,
    Task,
    TestReport,
    ToolLog,
    Workflow,
    utcnow,
)
from app.schemas.enums import ApprovalStatus, TaskStatus, WorkflowState
from app.services.event_bus import WorkflowEventBus, default_event_bus, to_sse_event_name


class ProjectRepository:
    """Repository for Project CRUD and factory-wide aggregate statistics."""

    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        project_id: str,
        name: str,
        prompt: str,
        target_stack: str,
        workspace_path: str,
    ) -> Project:
        project = Project(
            id=project_id,
            name=name,
            prompt=prompt,
            target_stack=target_stack,
            status=WorkflowState.CREATED.value,
            workspace_path=workspace_path,
        )
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def get(self, project_id: str) -> Project:
        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ResourceNotFoundError("Project", project_id)
        return project

    def list(self, skip: int = 0, limit: int = 50) -> Tuple[List[Project], int]:
        total = self.db.query(func.count(Project.id)).scalar() or 0
        items = (
            self.db.query(Project)
            .order_by(Project.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    def update(
        self,
        project_id: str,
        name: Optional[str] = None,
        status: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> Project:
        project = self.get(project_id)
        if name is not None:
            project.name = name
        if status is not None:
            project.status = status
        if error_message is not None:
            project.error_message = error_message
        project.updated_at = utcnow()
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete(self, project_id: str) -> None:
        project = self.get(project_id)
        self.db.delete(project)
        self.db.commit()

    def get_stats(self) -> Dict[str, int]:
        total_projects = self.db.query(func.count(Project.id)).scalar() or 0
        terminal_states = {
            WorkflowState.CREATED.value,
            WorkflowState.COMPLETED.value,
            WorkflowState.FAILED.value,
            WorkflowState.CANCELLED.value,
        }
        active_workflows = (
            self.db.query(func.count(Workflow.id))
            .filter(~Workflow.status.in_(terminal_states))
            .scalar()
            or 0
        )
        completed_workflows = (
            self.db.query(func.count(Workflow.id))
            .filter(Workflow.status == WorkflowState.COMPLETED.value)
            .scalar()
            or 0
        )
        failed_workflows = (
            self.db.query(func.count(Workflow.id))
            .filter(Workflow.status == WorkflowState.FAILED.value)
            .scalar()
            or 0
        )
        return {
            "total_projects": total_projects,
            "active_workflows": active_workflows,
            "completed_workflows": completed_workflows,
            "failed_workflows": failed_workflows,
        }


class WorkflowRepository:
    """Repository for Workflow records scoped strictly to a parent Project."""

    def __init__(self, db: Session):
        self.db = db

    def _ensure_project(self, project_id: str) -> None:
        exists = self.db.query(Project.id).filter(Project.id == project_id).first()
        if not exists:
            raise ResourceNotFoundError("Project", project_id)

    def create(
        self,
        project_id: str,
        max_retries: int = 3,
        require_approval: bool = False,
    ) -> Workflow:
        self._ensure_project(project_id)
        bounded_retries = max(0, min(int(max_retries), 3))
        workflow = Workflow(
            project_id=project_id,
            current_state=WorkflowState.CREATED.value,
            status=WorkflowState.CREATED.value,
            retry_count=0,
            max_retries=bounded_retries,
            require_approval=require_approval,
        )
        self.db.add(workflow)
        self.db.commit()
        self.db.refresh(workflow)
        return workflow

    def get(self, workflow_id: str, project_id: Optional[str] = None) -> Workflow:
        query = self.db.query(Workflow).filter(Workflow.id == workflow_id)
        if project_id is not None:
            query = query.filter(Workflow.project_id == project_id)
        workflow = query.first()
        if not workflow:
            raise ResourceNotFoundError("Workflow", workflow_id)
        return workflow

    def list_all(self, skip: int = 0, limit: int = 50) -> List[Workflow]:
        return (
            self.db.query(Workflow)
            .order_by(Workflow.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def list_by_project(self, project_id: str) -> List[Workflow]:
        self._ensure_project(project_id)
        return (
            self.db.query(Workflow)
            .filter(Workflow.project_id == project_id)
            .order_by(Workflow.created_at.desc())
            .all()
        )

    def update_state(
        self,
        workflow_id: str,
        current_state: WorkflowState,
        status: Optional[str] = None,
        retry_count: Optional[int] = None,
        error_message: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> Workflow:
        workflow = self.get(workflow_id, project_id=project_id)
        workflow.current_state = current_state.value
        workflow.status = status or current_state.value
        if retry_count is not None:
            workflow.retry_count = retry_count
        if error_message is not None:
            workflow.error_message = error_message

        now = utcnow()
        if workflow.started_at is None and current_state != WorkflowState.CREATED:
            workflow.started_at = now
        if current_state in {
            WorkflowState.COMPLETED,
            WorkflowState.FAILED,
            WorkflowState.CANCELLED,
        }:
            workflow.completed_at = now

        workflow.updated_at = now
        self.db.commit()
        self.db.refresh(workflow)
        return workflow

    def get_counts(self, workflow_id: str) -> Dict[str, int]:
        return {
            "task_count": self.db.query(func.count(Task.id))
            .filter(Task.workflow_id == workflow_id)
            .scalar()
            or 0,
            "artifact_count": self.db.query(func.count(Artifact.id))
            .filter(Artifact.workflow_id == workflow_id)
            .scalar()
            or 0,
            "event_count": self.db.query(func.count(Event.id))
            .filter(Event.workflow_id == workflow_id)
            .scalar()
            or 0,
            "test_report_count": self.db.query(func.count(TestReport.id))
            .filter(TestReport.workflow_id == workflow_id)
            .scalar()
            or 0,
        }


class TaskRepository:
    """Repository for Task and AgentExecution records with strict project scoping."""

    def __init__(self, db: Session):
        self.db = db

    def _verify_workflow_ownership(self, project_id: str, workflow_id: str) -> None:
        workflow = (
            self.db.query(Workflow)
            .filter(Workflow.id == workflow_id, Workflow.project_id == project_id)
            .first()
        )
        if not workflow:
            raise ResourceNotFoundError("Workflow", workflow_id)

    def create_task(
        self,
        project_id: str,
        workflow_id: str,
        title: str,
        assigned_agent: str,
        stage: str,
        description: Optional[str] = None,
        order_index: int = 0,
        retry_attempt: int = 0,
    ) -> Task:
        self._verify_workflow_ownership(project_id, workflow_id)
        task = Task(
            project_id=project_id,
            workflow_id=workflow_id,
            title=title,
            description=description,
            assigned_agent=assigned_agent,
            stage=stage,
            status=TaskStatus.PENDING.value,
            order_index=order_index,
            retry_attempt=retry_attempt,
        )
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    def get_task(self, project_id: str, task_id: str) -> Task:
        task = (
            self.db.query(Task)
            .filter(Task.id == task_id, Task.project_id == project_id)
            .first()
        )
        if not task:
            raise ResourceNotFoundError("Task", task_id)
        return task

    def list_by_project(self, project_id: str, workflow_id: Optional[str] = None) -> List[Task]:
        ProjectRepository(self.db).get(project_id)
        query = self.db.query(Task).filter(Task.project_id == project_id)
        if workflow_id is not None:
            query = query.filter(Task.workflow_id == workflow_id)
        return query.order_by(Task.order_index.asc(), Task.created_at.asc()).all()

    def update_task_status(
        self,
        project_id: str,
        task_id: str,
        status: TaskStatus,
        error_message: Optional[str] = None,
    ) -> Task:
        task = self.get_task(project_id, task_id)
        now = utcnow()
        task.status = status.value
        if status == TaskStatus.RUNNING and task.started_at is None:
            task.started_at = now
        if status in {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED, TaskStatus.SKIPPED}:
            task.completed_at = now
        if error_message is not None:
            task.error_message = error_message
        task.updated_at = now
        self.db.commit()
        self.db.refresh(task)
        return task

    def create_execution(
        self,
        project_id: str,
        workflow_id: str,
        agent_name: str,
        stage: str,
        task_id: Optional[str] = None,
        input_summary: Optional[str] = None,
    ) -> AgentExecution:
        self._verify_workflow_ownership(project_id, workflow_id)
        if task_id is not None:
            self.get_task(project_id, task_id)
        execution = AgentExecution(
            project_id=project_id,
            workflow_id=workflow_id,
            task_id=task_id,
            agent_name=agent_name,
            stage=stage,
            status=TaskStatus.RUNNING.value,
            input_summary=input_summary,
        )
        self.db.add(execution)
        self.db.commit()
        self.db.refresh(execution)
        return execution

    def complete_execution(
        self,
        project_id: str,
        execution_id: str,
        status: TaskStatus,
        output_summary: Optional[str] = None,
        token_usage: int = 0,
        duration_seconds: Optional[float] = None,
        error_message: Optional[str] = None,
    ) -> AgentExecution:
        execution = (
            self.db.query(AgentExecution)
            .filter(AgentExecution.id == execution_id, AgentExecution.project_id == project_id)
            .first()
        )
        if not execution:
            raise ResourceNotFoundError("AgentExecution", execution_id)
        execution.status = status.value
        execution.output_summary = output_summary
        execution.token_usage = token_usage
        execution.duration_seconds = duration_seconds
        execution.error_message = error_message
        execution.completed_at = utcnow()
        self.db.commit()
        self.db.refresh(execution)
        return execution

    def list_executions_by_project(
        self, project_id: str, workflow_id: Optional[str] = None
    ) -> List[AgentExecution]:
        ProjectRepository(self.db).get(project_id)
        query = self.db.query(AgentExecution).filter(AgentExecution.project_id == project_id)
        if workflow_id is not None:
            query = query.filter(AgentExecution.workflow_id == workflow_id)
        return query.order_by(AgentExecution.started_at.asc()).all()


class ArtifactRepository:
    """Repository for structured stage artifacts scoped strictly to a Project."""

    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        project_id: str,
        stage: str,
        artifact_type: str,
        file_path: str,
        content: dict,
        workflow_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> Artifact:
        ProjectRepository(self.db).get(project_id)
        if workflow_id is not None:
            WorkflowRepository(self.db).get(workflow_id, project_id=project_id)

        latest_version = (
            self.db.query(func.max(Artifact.version))
            .filter(Artifact.project_id == project_id, Artifact.stage == stage)
            .scalar()
            or 0
        )

        artifact = Artifact(
            project_id=project_id,
            workflow_id=workflow_id,
            task_id=task_id,
            stage=stage,
            artifact_type=artifact_type,
            version=latest_version + 1,
            file_path=file_path,
            content_json=json.dumps(content),
        )
        self.db.add(artifact)
        self.db.commit()
        self.db.refresh(artifact)
        return artifact

    def list_by_project(self, project_id: str, stage: Optional[str] = None) -> List[Artifact]:
        ProjectRepository(self.db).get(project_id)
        query = self.db.query(Artifact).filter(Artifact.project_id == project_id)
        if stage is not None:
            query = query.filter(Artifact.stage == stage)
        return query.order_by(Artifact.created_at.asc(), Artifact.version.asc()).all()

    def get_latest_for_stage(self, project_id: str, stage: str) -> Artifact:
        ProjectRepository(self.db).get(project_id)
        artifact = (
            self.db.query(Artifact)
            .filter(Artifact.project_id == project_id, Artifact.stage == stage)
            .order_by(Artifact.version.desc())
            .first()
        )
        if not artifact:
            raise ResourceNotFoundError("Artifact", f"{project_id}/{stage}")
        return artifact


class EventRepository:
    """Repository for ordered Events, ToolLogs, TestReports, and Approvals."""

    def __init__(self, db: Session, event_bus: Optional[WorkflowEventBus] = None):
        self.db = db
        self.event_bus = event_bus or default_event_bus

    def create_event(
        self,
        project_id: str,
        event_type: str,
        message: str,
        level: str = "INFO",
        source: str = "orchestrator",
        workflow_id: Optional[str] = None,
        payload: Optional[dict] = None,
    ) -> Event:
        ProjectRepository(self.db).get(project_id)
        if workflow_id is not None:
            WorkflowRepository(self.db).get(workflow_id, project_id=project_id)

        event_record = Event(
            project_id=project_id,
            workflow_id=workflow_id,
            event_type=event_type,
            level=level,
            source=source,
            message=message,
            payload_json=json.dumps(payload) if payload is not None else None,
        )
        self.db.add(event_record)
        self.db.commit()
        self.db.refresh(event_record)

        if workflow_id is not None:
            self.event_bus.publish(
                workflow_id,
                {
                    "id": event_record.id,
                    "event_uuid": event_record.event_uuid,
                    "project_id": event_record.project_id,
                    "workflow_id": event_record.workflow_id,
                    "event_type": event_record.event_type,
                    "sse_event": to_sse_event_name(event_record.event_type),
                    "level": event_record.level,
                    "source": event_record.source,
                    "message": event_record.message,
                    "payload": payload,
                    "created_at": event_record.created_at.isoformat(),
                },
            )

        return event_record

    def list_events_by_project(
        self,
        project_id: str,
        workflow_id: Optional[str] = None,
        after_id: int = 0,
        limit: int = 200,
    ) -> List[Event]:
        ProjectRepository(self.db).get(project_id)
        query = self.db.query(Event).filter(
            Event.project_id == project_id,
            Event.id > after_id,
        )
        if workflow_id is not None:
            query = query.filter(Event.workflow_id == workflow_id)
        return query.order_by(Event.id.asc()).limit(limit).all()

    def list_events_by_workflow(
        self,
        workflow_id: str,
        after_id: int = 0,
        limit: int = 200,
    ) -> List[Event]:
        WorkflowRepository(self.db).get(workflow_id)
        return (
            self.db.query(Event)
            .filter(Event.workflow_id == workflow_id, Event.id > after_id)
            .order_by(Event.id.asc())
            .limit(limit)
            .all()
        )

    def create_tool_log(
        self,
        project_id: str,
        agent_name: str,
        tool_name: str,
        arguments: dict,
        status: str,
        workflow_id: Optional[str] = None,
        result_summary: Optional[str] = None,
        error_message: Optional[str] = None,
        duration_seconds: Optional[float] = None,
    ) -> ToolLog:
        ProjectRepository(self.db).get(project_id)
        if workflow_id is not None:
            WorkflowRepository(self.db).get(workflow_id, project_id=project_id)

        tool_log = ToolLog(
            project_id=project_id,
            workflow_id=workflow_id,
            agent_name=agent_name,
            tool_name=tool_name,
            arguments_json=json.dumps(arguments),
            status=status,
            result_summary=result_summary,
            error_message=error_message,
            duration_seconds=duration_seconds,
        )
        self.db.add(tool_log)
        self.db.commit()
        self.db.refresh(tool_log)
        return tool_log

    def list_tool_logs_by_project(self, project_id: str) -> List[ToolLog]:
        ProjectRepository(self.db).get(project_id)
        return (
            self.db.query(ToolLog)
            .filter(ToolLog.project_id == project_id)
            .order_by(ToolLog.created_at.asc())
            .all()
        )

    def create_test_report(
        self,
        project_id: str,
        workflow_id: str,
        run_number: int,
        success: bool,
        exit_code: int,
        total_tests: int,
        passed_tests: int,
        failed_tests: int,
        duration_seconds: float,
        failures: List[dict],
        raw_output: str,
    ) -> TestReport:
        WorkflowRepository(self.db).get(workflow_id, project_id=project_id)
        report = TestReport(
            project_id=project_id,
            workflow_id=workflow_id,
            run_number=run_number,
            success=success,
            exit_code=exit_code,
            total_tests=total_tests,
            passed_tests=passed_tests,
            failed_tests=failed_tests,
            duration_seconds=duration_seconds,
            failures_json=json.dumps(failures),
            raw_output=raw_output,
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def list_test_reports(self, project_id: str, workflow_id: Optional[str] = None) -> List[TestReport]:
        ProjectRepository(self.db).get(project_id)
        query = self.db.query(TestReport).filter(TestReport.project_id == project_id)
        if workflow_id is not None:
            query = query.filter(TestReport.workflow_id == workflow_id)
        return query.order_by(TestReport.run_number.asc()).all()

    @staticmethod
    def _ensure_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @staticmethod
    def compute_payload_hash(serialized_payload: str) -> str:
        return hashlib.sha256(serialized_payload.encode("utf-8")).hexdigest()

    def create_approval(
        self,
        project_id: str,
        workflow_id: str,
        stage: str,
        action_type: str,
        payload: dict,
        requested_by: str = "ORCHESTRATOR",
        reason: Optional[str] = None,
        ttl_seconds: int = 900,
    ) -> ApprovalRecord:
        WorkflowRepository(self.db).get(workflow_id, project_id=project_id)
        serialized = json.dumps(payload, sort_keys=True)
        payload_hash = self.compute_payload_hash(serialized)
        expires_at = utcnow() + timedelta(seconds=max(1, int(ttl_seconds)))
        record = ApprovalRecord(
            project_id=project_id,
            workflow_id=workflow_id,
            stage=stage,
            action_type=action_type,
            requested_by=requested_by,
            reason=reason,
            payload_json=serialized,
            payload_hash=payload_hash,
            status=ApprovalStatus.PENDING.value,
            expires_at=expires_at,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def get_approval(self, approval_id: str) -> ApprovalRecord:
        record = self.db.query(ApprovalRecord).filter(ApprovalRecord.id == approval_id).first()
        if not record:
            raise ResourceNotFoundError("ApprovalRecord", approval_id)
        return record

    def list_approvals_by_workflow(self, workflow_id: str) -> List[ApprovalRecord]:
        WorkflowRepository(self.db).get(workflow_id)
        return (
            self.db.query(ApprovalRecord)
            .filter(ApprovalRecord.workflow_id == workflow_id)
            .order_by(ApprovalRecord.created_at.asc())
            .all()
        )

    def resolve_approval(
        self,
        approval_id: str,
        approved: bool,
        decision_note: Optional[str] = None,
        expected_workflow_id: Optional[str] = None,
        expected_payload_hash: Optional[str] = None,
    ) -> ApprovalRecord:
        record = self.get_approval(approval_id)

        if expected_workflow_id is not None and record.workflow_id != expected_workflow_id:
            raise ConflictError(
                f"Approval '{approval_id}' does not belong to workflow '{expected_workflow_id}'."
            )

        if record.status != ApprovalStatus.PENDING.value:
            raise ConflictError(
                f"Approval '{approval_id}' is already resolved with status '{record.status}'."
            )

        # Verify payload integrity checksum before resolving
        try:
            canonical_payload = json.dumps(json.loads(record.payload_json), sort_keys=True)
        except json.JSONDecodeError as exc:
            raise ConflictError(f"Approval '{approval_id}' payload JSON is corrupted.") from exc

        recomputed_hash = self.compute_payload_hash(canonical_payload)
        if not hmac.compare_digest(recomputed_hash, record.payload_hash):
            raise ConflictError(
                f"Approval '{approval_id}' failed SHA-256 payload integrity verification."
            )
        if expected_payload_hash is not None and not hmac.compare_digest(
            expected_payload_hash, record.payload_hash
        ):
            raise ConflictError(
                f"Approval '{approval_id}' payload checksum mismatch against requested operation."
            )

        # Enforce expiration boundary
        now = utcnow()
        if record.expires_at is not None and now > self._ensure_utc(record.expires_at):
            record.status = ApprovalStatus.EXPIRED.value
            record.resolved_at = now
            self.db.commit()
            self.db.refresh(record)
            self.create_event(
                project_id=record.project_id,
                workflow_id=record.workflow_id,
                event_type="approval_expired",
                level="WARNING",
                source="approval_gate",
                message=f"Approval '{approval_id}' for stage '{record.stage}' expired before decision.",
                payload={"approval_id": approval_id, "stage": record.stage},
            )
            raise ConflictError(f"Approval '{approval_id}' has expired.")

        record.status = ApprovalStatus.APPROVED.value if approved else ApprovalStatus.REJECTED.value
        record.decision_note = decision_note
        record.resolved_at = now
        self.db.commit()
        self.db.refresh(record)
        return record
