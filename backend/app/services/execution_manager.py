"""Asynchronous execution manager isolating HTTP handlers from background workflows."""

import asyncio
from dataclasses import dataclass, field
import logging
import threading
from typing import Callable, Dict, List, Optional
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.database.models import AgentExecution, Project, Task, Workflow, utcnow
from app.database.repository import EventRepository, ProjectRepository, WorkflowRepository
from app.database.session import SessionLocal
from app.llm.base import BaseLLMProvider
from app.llm.gemini_provider import GeminiLLMProvider
from app.orchestrator.engine import WorkflowOrchestrator, WorkflowSummary
from app.orchestrator.state_machine import TERMINAL_STATES
from app.schemas.enums import EventLevel, TaskStatus, WorkflowState
from app.services.event_bus import WorkflowEventBus, default_event_bus
from app.services.execution_service import ExecutionInterface
from app.services.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)


@dataclass
class ActiveWorkflowHandle:
    """Tracks an in-flight background workflow execution."""

    workflow_id: str
    project_id: str
    cancel_event: threading.Event = field(default_factory=threading.Event)
    task: Optional[asyncio.Task] = None


class WorkflowExecutionManager:
    """
    Coordinates non-blocking background execution of WorkflowOrchestrator instances.

    NOTE ON DURABILITY:
    Active task handles live in process memory. If the server process crashes or restarts
    mid-execution, background threads cannot auto-resume; however, persisted SQLite workflow,
    task, artifact, and event records remain intact for post-crash inspection.
    """

    def __init__(
        self,
        session_factory: sessionmaker = SessionLocal,
        llm_provider_factory: Optional[Callable[[], BaseLLMProvider]] = None,
        workspace_service: Optional[WorkspaceService] = None,
        execution_service_factory: Optional[Callable[[], Optional[ExecutionInterface]]] = None,
        event_bus: Optional[WorkflowEventBus] = None,
    ):
        self.session_factory = session_factory
        self.llm_provider_factory = llm_provider_factory or GeminiLLMProvider
        self.workspace_service = workspace_service or WorkspaceService()
        self.execution_service_factory = execution_service_factory
        self.event_bus = event_bus or default_event_bus

        self._lock = threading.Lock()
        self._active_runs: Dict[str, ActiveWorkflowHandle] = {}

    def is_running(self, workflow_id: str) -> bool:
        """Check whether a workflow currently has an active in-memory execution handle."""
        with self._lock:
            return workflow_id in self._active_runs

    def reconcile_stale_workflows(
        self,
        reason: str = "Workflow interrupted by unexpected server restart before completion.",
    ) -> List[str]:
        """
        Reconcile workflows left in active non-terminal states after an unexpected restart.
        Never modifies CREATED, COMPLETED, FAILED, CANCELLED, or currently running workflows.
        """
        non_stale_states = {
            WorkflowState.CREATED.value,
            WorkflowState.PAUSED_FOR_APPROVAL.value,
            WorkflowState.COMPLETED.value,
            WorkflowState.FAILED.value,
            WorkflowState.CANCELLED.value,
        }
        reconciled_ids: List[str] = []

        with self._lock:
            active_ids = set(self._active_runs.keys())

        db: Session = self.session_factory()
        try:
            stale_workflows = (
                db.query(Workflow)
                .filter(~Workflow.current_state.in_(non_stale_states))
                .all()
            )
            now = utcnow()
            event_repo = EventRepository(db, event_bus=self.event_bus)

            for wf in stale_workflows:
                if wf.id in active_ids:
                    continue

                previous_state = wf.current_state
                wf.current_state = WorkflowState.FAILED.value
                wf.status = WorkflowState.FAILED.value
                wf.error_message = reason
                wf.completed_at = now
                wf.updated_at = now

                project = db.query(Project).filter(Project.id == wf.project_id).first()
                if project is not None and project.status not in non_stale_states:
                    project.status = WorkflowState.FAILED.value
                    project.error_message = reason
                    project.updated_at = now

                stale_tasks = (
                    db.query(Task)
                    .filter(
                        Task.workflow_id == wf.id,
                        Task.status.in_([TaskStatus.PENDING.value, TaskStatus.RUNNING.value]),
                    )
                    .all()
                )
                for task in stale_tasks:
                    task.status = TaskStatus.FAILED.value
                    task.error_message = reason
                    task.completed_at = now
                    task.updated_at = now

                stale_execs = (
                    db.query(AgentExecution)
                    .filter(
                        AgentExecution.workflow_id == wf.id,
                        AgentExecution.status == TaskStatus.RUNNING.value,
                    )
                    .all()
                )
                for execution in stale_execs:
                    execution.status = TaskStatus.FAILED.value
                    execution.error_message = reason
                    execution.completed_at = now

                db.commit()

                event_repo.create_event(
                    project_id=wf.project_id,
                    workflow_id=wf.id,
                    event_type="workflow_failed",
                    level=EventLevel.ERROR.value,
                    source="startup_recovery",
                    message=f"Startup recovery marked interrupted workflow from '{previous_state}' as FAILED: {reason}",
                    payload={
                        "previous_state": previous_state,
                        "recovery": "startup_reconciliation",
                    },
                )
                reconciled_ids.append(wf.id)
        except Exception:
            db.rollback()
            logger.exception("Failed during startup reconciliation of stale workflows.")
        finally:
            db.close()

        return reconciled_ids

    async def start_workflow(self, workflow_id: str) -> dict:
        """
        Validate state, guard against duplicate concurrent starts, and schedule
        non-blocking execution via asyncio.create_task + asyncio.to_thread.
        """
        with self._lock:
            if workflow_id in self._active_runs:
                raise ConflictError(f"Workflow '{workflow_id}' is already running.")

            db: Session = self.session_factory()
            try:
                wf_repo = WorkflowRepository(db)
                workflow = wf_repo.get(workflow_id)
                current_state = WorkflowState(workflow.current_state)

                if current_state in TERMINAL_STATES:
                    raise ConflictError(
                        f"Cannot start workflow '{workflow_id}' from terminal state '{current_state.value}'."
                    )
                if current_state not in {WorkflowState.CREATED, WorkflowState.PAUSED_FOR_APPROVAL}:
                    raise ConflictError(
                        f"Workflow '{workflow_id}' cannot be started from active state '{current_state.value}'."
                    )

                handle = ActiveWorkflowHandle(
                    workflow_id=workflow.id,
                    project_id=workflow.project_id,
                )
                self._active_runs[workflow.id] = handle
            finally:
                db.close()

        handle.task = asyncio.create_task(
            self._run_in_background(handle),
            name=f"workflow-{handle.workflow_id}",
        )
        return {
            "workflow_id": handle.workflow_id,
            "project_id": handle.project_id,
            "status": current_state.value,
            "current_state": current_state.value,
            "accepted": True,
            "message": (
                "Workflow execution resumed."
                if current_state == WorkflowState.PAUSED_FOR_APPROVAL
                else "Workflow execution scheduled."
            ),
        }

    async def resume_workflow_after_approval(self, workflow_id: str) -> dict:
        """Resume a workflow paused for human approval."""
        return await self.start_workflow(workflow_id)

    def abort_rejected_workflow(
        self,
        workflow_id: str,
        reason: str = "Operation rejected by human approver.",
    ) -> None:
        """Cancel a workflow paused for approval when the pending operation is rejected."""
        db: Session = self.session_factory()
        try:
            wf = WorkflowRepository(db).get(workflow_id)
            if WorkflowState(wf.current_state) in TERMINAL_STATES:
                return
            orchestrator = WorkflowOrchestrator(
                db=db,
                llm_provider=self.llm_provider_factory(),
                workspace_service=self.workspace_service,
                event_bus=self.event_bus,
            )
            orchestrator.cancel_workflow(wf.project_id, wf.id, reason=reason)
        finally:
            db.close()

    async def cancel_workflow(
        self, workflow_id: str, reason: str = "Workflow cancelled by API request."
    ) -> dict:
        """
        Request cooperative cancellation for a workflow.
        Prevents cancelling already terminal workflows and updates DB immediately for CREATED workflows.
        """
        with self._lock:
            handle = self._active_runs.get(workflow_id)
            if handle is not None:
                handle.cancel_event.set()

        db: Session = self.session_factory()
        try:
            wf_repo = WorkflowRepository(db)
            workflow = wf_repo.get(workflow_id)
            current_state = WorkflowState(workflow.current_state)

            if current_state in TERMINAL_STATES:
                raise ConflictError(
                    f"Cannot cancel workflow '{workflow_id}' already in terminal state '{current_state.value}'."
                )

            if handle is None:
                # Workflow is CREATED (not started in background); transition immediately to CANCELLED
                orchestrator = WorkflowOrchestrator(
                    db=db,
                    llm_provider=self.llm_provider_factory(),
                    workspace_service=self.workspace_service,
                    event_bus=self.event_bus,
                )
                orchestrator.cancel_workflow(workflow.project_id, workflow.id, reason=reason)
                db.refresh(workflow)

            return {
                "workflow_id": workflow.id,
                "project_id": workflow.project_id,
                "status": workflow.status if handle is None else workflow.status,
                "cancellation_requested": True,
                "message": "Workflow cancelled." if handle is None else "Cooperative cancellation requested.",
            }
        finally:
            db.close()

    async def wait_for_workflow(self, workflow_id: str, timeout: float = 15.0) -> Optional[WorkflowSummary]:
        """Await an active background task handle (primarily for deterministic testing and shutdown)."""
        with self._lock:
            handle = self._active_runs.get(workflow_id)
        if handle is None or handle.task is None:
            return None
        return await asyncio.wait_for(asyncio.shield(handle.task), timeout=timeout)

    async def shutdown(self, timeout: float = 5.0) -> None:
        """Signal cooperative cancellation to active workflows during app shutdown."""
        with self._lock:
            handles = list(self._active_runs.values())

        for handle in handles:
            handle.cancel_event.set()

        tasks = [h.task for h in handles if h.task is not None and not h.task.done()]
        if tasks:
            await asyncio.wait(tasks, timeout=timeout)

    async def _run_in_background(self, handle: ActiveWorkflowHandle) -> Optional[WorkflowSummary]:
        try:
            return await asyncio.to_thread(self._execute_sync_worker, handle)
        finally:
            with self._lock:
                self._active_runs.pop(handle.workflow_id, None)

    def _execute_sync_worker(self, handle: ActiveWorkflowHandle) -> Optional[WorkflowSummary]:
        """Run synchronous WorkflowOrchestrator inside a worker thread with its own SQLAlchemy session."""
        db: Session = self.session_factory()
        try:
            llm_provider = self.llm_provider_factory()
            exec_service = (
                self.execution_service_factory()
                if self.execution_service_factory is not None
                else None
            )
            orchestrator = WorkflowOrchestrator(
                db=db,
                llm_provider=llm_provider,
                workspace_service=self.workspace_service,
                execution_service=exec_service,
                event_bus=self.event_bus,
            )
            return orchestrator.execute_workflow(
                project_id=handle.project_id,
                workflow_id=handle.workflow_id,
                cancel_event=handle.cancel_event,
            )
        except Exception as exc:
            logger.exception(
                "Unhandled exception during background execution of workflow %s",
                handle.workflow_id,
            )
            self._record_unexpected_failure(db, handle, str(exc))
            return None
        finally:
            db.close()

    def _record_unexpected_failure(
        self, db: Session, handle: ActiveWorkflowHandle, error_message: str
    ) -> None:
        """Ensure terminal FAILED state and event are persisted if orchestrator crashes unexpectedly."""
        try:
            db.rollback()
            wf_repo = WorkflowRepository(db)
            proj_repo = ProjectRepository(db)
            event_repo = EventRepository(db, event_bus=self.event_bus)

            wf = wf_repo.get(handle.workflow_id, project_id=handle.project_id)
            if WorkflowState(wf.current_state) not in TERMINAL_STATES:
                wf_repo.update_state(
                    workflow_id=handle.workflow_id,
                    current_state=WorkflowState.FAILED,
                    status=WorkflowState.FAILED.value,
                    error_message=error_message,
                    project_id=handle.project_id,
                )
                proj_repo.update(
                    project_id=handle.project_id,
                    status=WorkflowState.FAILED.value,
                    error_message=error_message,
                )
                event_repo.create_event(
                    project_id=handle.project_id,
                    workflow_id=handle.workflow_id,
                    event_type="workflow_failed",
                    level=EventLevel.ERROR.value,
                    source="execution_manager",
                    message=f"Unexpected execution error: {error_message}",
                    payload={"error": error_message},
                )
        except Exception:
            logger.exception("Failed to record fallback failure state for workflow %s", handle.workflow_id)
