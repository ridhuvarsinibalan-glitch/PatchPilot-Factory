"""Central Orchestrator coordinating the 6-agent SDLC workflow and SQLite persistence."""

from datetime import datetime, timezone
import json
import logging
import threading
import time
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.architecture_agent import ArchitectureAgent
from app.agents.base import AgentExecutionResult, BaseAgent
from app.agents.coding_agent import CodingAgent
from app.agents.context import ProjectContext
from app.agents.debugging_agent import DebuggingAgent
from app.agents.documentation_agent import DocumentationAgent
from app.agents.requirements_agent import RequirementsAgent
from app.agents.testing_agent import TestingAgent
from app.core.config import settings
from app.database.repository import (
    ArtifactRepository,
    EventRepository,
    ProjectRepository,
    TaskRepository,
    WorkflowRepository,
)
from app.llm.base import BaseLLMProvider
from app.orchestrator.state_machine import TERMINAL_STATES, validate_transition
from app.schemas.enums import (
    AgentRole,
    ApprovalStatus,
    EventLevel,
    TaskStatus,
    ToolLogStatus,
    WorkflowState,
)
from app.schemas.handoffs import (
    ArchitectureSpecification,
    DebuggingReport,
    GeneratedProjectArtifacts,
    ProjectDocumentation,
    RequirementsSpecification,
    TestExecutionReport,
)
from app.services.event_bus import WorkflowEventBus, default_event_bus
from app.services.execution_service import (
    ExecutionInterface,
    ToolAuditRecord,
    WorkspaceExecutionService,
)
from app.services.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)


class WorkflowSummary(BaseModel):
    """Final structured execution summary produced by the Central Orchestrator."""

    project_id: str
    workflow_id: str
    final_state: WorkflowState
    completed_stages: List[str] = Field(default_factory=list)
    debug_retries_used: int = 0
    total_tests_run: int = 0
    tests_passed: Optional[bool] = None
    total_token_usage: int = 0
    duration_seconds: float = 0.0
    is_mock: bool = False
    generated_files: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None


class WorkflowOrchestrator:
    """
    Deterministic multi-agent coordinator driving:
    Requirements -> Architecture -> Coding -> Testing -> (Debugging -> Retesting) -> Documentation.
    """

    def __init__(
        self,
        db: Session,
        llm_provider: BaseLLMProvider,
        workspace_service: Optional[WorkspaceService] = None,
        execution_service: Optional[ExecutionInterface] = None,
        agents: Optional[Dict[AgentRole, BaseAgent]] = None,
        event_bus: Optional[WorkflowEventBus] = None,
    ):
        self.db = db
        self.llm_provider = llm_provider
        self.workspace_service = workspace_service or WorkspaceService()
        self.execution_service = execution_service or WorkspaceExecutionService(
            workspace_service=self.workspace_service
        )
        self.event_bus = event_bus or default_event_bus

        self.project_repo = ProjectRepository(db)
        self.workflow_repo = WorkflowRepository(db)
        self.task_repo = TaskRepository(db)
        self.artifact_repo = ArtifactRepository(db)
        self.event_repo = EventRepository(db, event_bus=self.event_bus)
        self._active_workflow_id: Optional[str] = None

        if isinstance(self.execution_service, WorkspaceExecutionService) and not self.execution_service.has_audit_logger():
            self.execution_service.set_audit_logger(self._record_tool_audit)

        default_agents: Dict[AgentRole, BaseAgent] = {
            AgentRole.REQUIREMENTS: RequirementsAgent(llm_provider),
            AgentRole.ARCHITECTURE: ArchitectureAgent(llm_provider),
            AgentRole.CODING: CodingAgent(llm_provider, self.execution_service),
            AgentRole.TESTING: TestingAgent(llm_provider, self.execution_service),
            AgentRole.DEBUGGING: DebuggingAgent(llm_provider, self.execution_service),
            AgentRole.DOCUMENTATION: DocumentationAgent(llm_provider, self.execution_service),
        }
        if agents:
            default_agents.update(agents)
        self.agents = default_agents

    def cancel_workflow(self, project_id: str, workflow_id: str, reason: str = "Cancelled by user.") -> None:
        """Mark an active workflow and pending tasks as CANCELLED in SQLite."""
        workflow = self.workflow_repo.get(workflow_id, project_id=project_id)
        current = WorkflowState(workflow.current_state)
        if current in TERMINAL_STATES:
            return
        validate_transition(current, WorkflowState.CANCELLED)
        self.workflow_repo.update_state(
            workflow_id=workflow_id,
            current_state=WorkflowState.CANCELLED,
            status=WorkflowState.CANCELLED.value,
            error_message=reason,
            project_id=project_id,
        )
        self.project_repo.update(project_id, status=WorkflowState.CANCELLED.value, error_message=reason)
        for task in self.task_repo.list_by_project(project_id, workflow_id=workflow_id):
            if task.status in {TaskStatus.PENDING.value, TaskStatus.RUNNING.value}:
                self.task_repo.update_task_status(project_id, task.id, TaskStatus.CANCELLED, error_message=reason)
        self.event_repo.create_event(
            project_id=project_id,
            workflow_id=workflow_id,
            event_type="workflow_cancelled",
            level=EventLevel.WARNING.value,
            message=reason,
        )

    def execute_workflow(
        self,
        project_id: str,
        workflow_id: Optional[str] = None,
        max_retries: Optional[int] = None,
        cancel_event: Optional[threading.Event] = None,
        require_approval: Optional[bool] = None,
    ) -> WorkflowSummary:
        """Execute (or resume) the SDLC multi-agent pipeline synchronously for a project."""
        start_time = time.perf_counter()
        project = self.project_repo.get(project_id)
        workspace_path = self.workspace_service.initialize_workspace(project_id)

        configured_retries = max(
            0,
            min(
                max_retries if max_retries is not None else settings.max_debug_retries,
                3,
            ),
        )
        if workflow_id is None:
            workflow = self.workflow_repo.create(
                project_id=project_id,
                max_retries=configured_retries,
                require_approval=bool(require_approval) if require_approval is not None else False,
            )
        else:
            workflow = self.workflow_repo.get(workflow_id, project_id=project_id)

        effective_require_approval = (
            bool(workflow.require_approval)
            if require_approval is None
            else bool(require_approval)
        )
        effective_max_retries = max(0, min(int(workflow.max_retries), 3))
        context = ProjectContext(
            project_id=project.id,
            workflow_id=workflow.id,
            project_name=project.name,
            user_prompt=project.prompt,
            target_stack=project.target_stack,
            workspace_path=workspace_path,
            current_state=WorkflowState(workflow.current_state),
            retry_count=workflow.retry_count,
            max_retries=effective_max_retries,
        )

        completed_stages: List[str] = []
        total_tokens = 0
        task_order = len(self.task_repo.list_by_project(project_id, workflow_id=workflow.id))
        self._active_workflow_id = workflow.id

        try:
            return self._execute_pipeline(
                project_id=project_id,
                project=project,
                workflow=workflow,
                workspace_path=workspace_path,
                context=context,
                completed_stages=completed_stages,
                total_tokens=total_tokens,
                task_order=task_order,
                start_time=start_time,
                cancel_event=cancel_event,
                require_approval=effective_require_approval,
            )
        finally:
            self._active_workflow_id = None

    def _record_tool_audit(self, entry: ToolAuditRecord) -> None:
        """Persist granular tool invocation and RBAC denial records to SQLite tool_logs."""
        try:
            self.event_repo.create_tool_log(
                project_id=entry.project_id,
                workflow_id=self._active_workflow_id,
                agent_name=entry.agent_role.value,
                tool_name=entry.tool_name,
                arguments={**entry.arguments, "timestamp": entry.timestamp},
                status=entry.status.value,
                result_summary=entry.result_summary,
                error_message=entry.error_message,
                duration_seconds=entry.duration_seconds,
            )
        except Exception:
            logger.exception("Failed to persist tool audit log for %s.%s", entry.agent_role.value, entry.tool_name)

    def _hydrate_context_from_persistence(
        self,
        project_id: str,
        workflow_id: str,
        context: ProjectContext,
        completed_stages: List[str],
    ) -> None:
        """Restore completed stage artifacts and test/debug history for safe resume without rerunning completed agents."""
        artifacts = [
            a
            for a in self.artifact_repo.list_by_project(project_id)
            if a.workflow_id == workflow_id
        ]
        for art in artifacts:
            data = json.loads(art.content_json)
            if art.stage == WorkflowState.REQUIREMENTS_ANALYSIS.value:
                context.requirements = RequirementsSpecification.model_validate(data)
                if WorkflowState.REQUIREMENTS_ANALYSIS.value not in completed_stages:
                    completed_stages.append(WorkflowState.REQUIREMENTS_ANALYSIS.value)
            elif art.stage == WorkflowState.ARCHITECTURE_DESIGN.value:
                context.architecture = ArchitectureSpecification.model_validate(data)
                if WorkflowState.ARCHITECTURE_DESIGN.value not in completed_stages:
                    completed_stages.append(WorkflowState.ARCHITECTURE_DESIGN.value)
            elif art.stage == WorkflowState.CODE_GENERATION.value:
                context.generated_artifacts = GeneratedProjectArtifacts.model_validate(data)
                if WorkflowState.CODE_GENERATION.value not in completed_stages:
                    completed_stages.append(WorkflowState.CODE_GENERATION.value)
            elif art.stage == WorkflowState.DEBUGGING.value:
                dbg = DebuggingReport.model_validate(data)
                if not any(d.iteration == dbg.iteration for d in context.debugging_history):
                    context.debugging_history.append(dbg)
                completed_stages.append(WorkflowState.DEBUGGING.value)
            elif art.stage == WorkflowState.DOCUMENTATION.value:
                context.documentation = ProjectDocumentation.model_validate(data)
                if WorkflowState.DOCUMENTATION.value not in completed_stages:
                    completed_stages.append(WorkflowState.DOCUMENTATION.value)

        reports = self.event_repo.list_test_reports(project_id, workflow_id=workflow_id)
        for rep in reports:
            failures = json.loads(rep.failures_json) if rep.failures_json else []
            parsed = TestExecutionReport(
                success=rep.success,
                exit_code=rep.exit_code,
                total_tests=rep.total_tests,
                passed_tests=rep.passed_tests,
                failed_tests=rep.failed_tests,
                duration_seconds=rep.duration_seconds,
                failures=failures,
                raw_output=rep.raw_output,
            )
            context.test_history.append(parsed)
            context.test_report = parsed
            stage_label = WorkflowState.RETESTING.value if rep.run_number > 1 else WorkflowState.TESTING.value
            completed_stages.append(stage_label)
        if len(context.test_history) >= 1 and context.debugging_history:
            context.is_retest = True

    def _execute_pipeline(
        self,
        *,
        project_id: str,
        project,
        workflow,
        workspace_path,
        context: ProjectContext,
        completed_stages: List[str],
        total_tokens: int,
        task_order: int,
        start_time: float,
        cancel_event: Optional[threading.Event],
        require_approval: bool = False,
    ) -> WorkflowSummary:
        is_resume = context.current_state != WorkflowState.CREATED
        if is_resume:
            self._hydrate_context_from_persistence(project_id, workflow.id, context, completed_stages)

        self.event_repo.create_event(
            project_id=project_id,
            workflow_id=workflow.id,
            event_type="workflow_started",
            message=(
                f"Orchestrator resumed workflow for '{project.name}'."
                if is_resume
                else f"Orchestrator started workflow for '{project.name}'."
            ),
            payload={
                "max_retries": context.max_retries,
                "require_approval": require_approval,
                "is_mock": self.llm_provider.is_mock,
                "resumed": is_resume,
            },
        )

        def _is_cancelled() -> bool:
            if cancel_event is not None and cancel_event.is_set():
                return True
            latest_wf = self.workflow_repo.get(workflow.id, project_id=project_id)
            return latest_wf.current_state == WorkflowState.CANCELLED.value

        def _abort_cancelled() -> WorkflowSummary:
            self.cancel_workflow(project_id, workflow.id, reason="Workflow cancelled during execution.")
            return WorkflowSummary(
                project_id=project_id,
                workflow_id=workflow.id,
                final_state=WorkflowState.CANCELLED,
                completed_stages=completed_stages,
                debug_retries_used=context.retry_count,
                total_tests_run=len(context.test_history),
                tests_passed=context.test_report.success if context.test_report else None,
                total_token_usage=total_tokens,
                duration_seconds=round(time.perf_counter() - start_time, 4),
                is_mock=self.llm_provider.is_mock,
                error_message="Workflow cancelled.",
            )

        def _fail(error_msg: str) -> WorkflowSummary:
            self._transition(context, WorkflowState.FAILED, error_message=error_msg)
            self.event_repo.create_event(
                project_id=project_id,
                workflow_id=workflow.id,
                event_type="workflow_failed",
                level=EventLevel.ERROR.value,
                message=error_msg,
                payload={"failed_stage": context.current_state.value},
            )
            files = (
                [item.relative_path for item in context.generated_artifacts.manifest]
                if context.generated_artifacts
                else []
            )
            return WorkflowSummary(
                project_id=project_id,
                workflow_id=workflow.id,
                final_state=WorkflowState.FAILED,
                completed_stages=completed_stages,
                debug_retries_used=context.retry_count,
                total_tests_run=len(context.test_history),
                tests_passed=context.test_report.success if context.test_report else None,
                total_token_usage=total_tokens,
                duration_seconds=round(time.perf_counter() - start_time, 4),
                is_mock=self.llm_provider.is_mock,
                generated_files=files,
                error_message=error_msg,
            )

        def _run_stage(
            target_state: WorkflowState,
            agent_role: AgentRole,
            task_title: str,
            artifact_file: str,
            retry_attempt: int = 0,
        ) -> Optional[AgentExecutionResult]:
            nonlocal task_order, total_tokens
            task_order += 1
            self._transition(context, target_state)

            task = self.task_repo.create_task(
                project_id=project_id,
                workflow_id=workflow.id,
                title=task_title,
                assigned_agent=agent_role.value,
                stage=target_state.value,
                order_index=task_order,
                retry_attempt=retry_attempt,
            )
            self.task_repo.update_task_status(project_id, task.id, TaskStatus.RUNNING)

            agent = self.agents[agent_role]
            execution = self.task_repo.create_execution(
                project_id=project_id,
                workflow_id=workflow.id,
                task_id=task.id,
                agent_name=agent.agent_name,
                stage=target_state.value,
                input_summary=json.dumps({"stage": target_state.value, "retry_attempt": retry_attempt}),
            )

            self.event_repo.create_event(
                project_id=project_id,
                workflow_id=workflow.id,
                event_type="agent_started",
                source=agent.agent_id,
                message=f"{agent.agent_name} started stage {target_state.value}.",
            )

            result = agent.run(context)
            total_tokens += result.token_usage

            if result.status != TaskStatus.COMPLETED or result.output is None:
                err = result.error_message or f"{agent.agent_name} failed without details."
                self.task_repo.update_task_status(project_id, task.id, TaskStatus.FAILED, error_message=err)
                self.task_repo.complete_execution(
                    project_id=project_id,
                    execution_id=execution.id,
                    status=TaskStatus.FAILED,
                    token_usage=result.token_usage,
                    duration_seconds=result.duration_seconds,
                    error_message=err,
                )
                self.event_repo.create_event(
                    project_id=project_id,
                    workflow_id=workflow.id,
                    event_type="agent_failed",
                    level=EventLevel.ERROR.value,
                    source=agent.agent_id,
                    message=err,
                )
                return None

            # Persist structured artifact to .patchpilot/ and SQLite
            rel_artifact_path = f".patchpilot/{artifact_file}"
            disk_path = workspace_path / ".patchpilot" / artifact_file
            disk_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_dict = result.output.model_dump()
            disk_path.write_text(json.dumps(artifact_dict, indent=2), encoding="utf-8")

            self.artifact_repo.create(
                project_id=project_id,
                workflow_id=workflow.id,
                task_id=task.id,
                stage=target_state.value,
                artifact_type=result.output.__class__.__name__,
                file_path=rel_artifact_path,
                content=artifact_dict,
            )

            # Record summary tool audit only when execution service lacks granular tool auditing
            if "files_written" in result.output_metadata and not (
                isinstance(self.execution_service, WorkspaceExecutionService)
                and self.execution_service.has_audit_logger()
            ):
                self.event_repo.create_tool_log(
                    project_id=project_id,
                    workflow_id=workflow.id,
                    agent_name=agent.agent_id,
                    tool_name="write_file",
                    arguments={"files": result.output_metadata["files_written"]},
                    status=ToolLogStatus.COMPLETED.value,
                    result_summary=f"Wrote {len(result.output_metadata['files_written'])} file(s).",
                    duration_seconds=result.duration_seconds,
                )

            self.event_repo.create_event(
                project_id=project_id,
                workflow_id=workflow.id,
                event_type="agent.progress",
                source=agent.agent_id,
                message=f"{agent.agent_name} persisted validated artifact '{rel_artifact_path}'.",
                payload={"stage": target_state.value, "artifact_path": rel_artifact_path},
            )

            self.task_repo.update_task_status(project_id, task.id, TaskStatus.COMPLETED)
            self.task_repo.complete_execution(
                project_id=project_id,
                execution_id=execution.id,
                status=TaskStatus.COMPLETED,
                output_summary=json.dumps(result.output_metadata),
                token_usage=result.token_usage,
                duration_seconds=result.duration_seconds,
            )
            self.event_repo.create_event(
                project_id=project_id,
                workflow_id=workflow.id,
                event_type="agent_completed",
                source=agent.agent_id,
                message=f"{agent.agent_name} completed stage {target_state.value}.",
                payload=result.output_metadata,
            )
            completed_stages.append(target_state.value)
            return result

        def _pause_for_approval_summary() -> WorkflowSummary:
            files = (
                [item.relative_path for item in context.generated_artifacts.manifest]
                if context.generated_artifacts
                else []
            )
            return WorkflowSummary(
                project_id=project_id,
                workflow_id=workflow.id,
                final_state=WorkflowState.PAUSED_FOR_APPROVAL,
                completed_stages=completed_stages,
                debug_retries_used=context.retry_count,
                total_tests_run=len(context.test_history),
                tests_passed=context.test_report.success if context.test_report else None,
                total_token_usage=total_tokens,
                duration_seconds=round(time.perf_counter() - start_time, 4),
                is_mock=self.llm_provider.is_mock,
                generated_files=files,
                error_message=None,
            )

        def _check_approval_gate(
            *,
            stage: WorkflowState,
            action_type: str,
            requested_by: str,
            reason: str,
            payload: dict,
        ) -> str:
            """
            Enforce human approval before gated operations when require_approval is enabled.
            Returns 'PROCEED', 'PAUSED', 'REJECTED', or 'EXPIRED'.
            """
            if not require_approval:
                return "PROCEED"

            approvals = [
                a
                for a in self.event_repo.list_approvals_by_workflow(workflow.id)
                if a.stage == stage.value and a.action_type == action_type
            ]
            latest = approvals[-1] if approvals else None
            now = datetime.now(timezone.utc)

            if latest is not None:
                if latest.status == ApprovalStatus.APPROVED.value:
                    recomputed = self.event_repo.compute_payload_hash(
                        json.dumps(json.loads(latest.payload_json), sort_keys=True)
                    )
                    if recomputed != latest.payload_hash:
                        return "EXPIRED"
                    return "PROCEED"
                if latest.status == ApprovalStatus.REJECTED.value:
                    return "REJECTED"
                if latest.status == ApprovalStatus.EXPIRED.value:
                    return "EXPIRED"
                if latest.status == ApprovalStatus.PENDING.value:
                    if latest.expires_at is not None and now > self.event_repo._ensure_utc(latest.expires_at):
                        latest.status = ApprovalStatus.EXPIRED.value
                        latest.resolved_at = now
                        self.db.commit()
                        return "EXPIRED"
                    if context.current_state != WorkflowState.PAUSED_FOR_APPROVAL:
                        self._transition(context, WorkflowState.PAUSED_FOR_APPROVAL)
                    return "PAUSED"

            record = self.event_repo.create_approval(
                project_id=project_id,
                workflow_id=workflow.id,
                stage=stage.value,
                action_type=action_type,
                payload=payload,
                requested_by=requested_by,
                reason=reason,
            )
            self._transition(context, WorkflowState.PAUSED_FOR_APPROVAL)
            self.event_repo.create_event(
                project_id=project_id,
                workflow_id=workflow.id,
                event_type="approval_requested",
                level=EventLevel.WARNING.value,
                source="approval_gate",
                message=f"Human approval required for stage '{stage.value}' ({action_type}).",
                payload={
                    "approval_id": record.id,
                    "stage": stage.value,
                    "action_type": action_type,
                    "requested_by": requested_by,
                    "reason": reason,
                    "files_affected": payload.get("files_affected", []),
                    "expires_at": record.expires_at.isoformat() if record.expires_at else None,
                },
            )
            return "PAUSED"

        # --- Stage 1: Requirements Analysis ---
        if context.requirements is None:
            if _is_cancelled():
                return _abort_cancelled()
            req_res = _run_stage(
                WorkflowState.REQUIREMENTS_ANALYSIS,
                AgentRole.REQUIREMENTS,
                "Analyze user requirements",
                "requirements.json",
            )
            if req_res is None:
                return _fail("Requirements analysis failed.")
            context.requirements = RequirementsSpecification.model_validate(req_res.output.model_dump())

        # --- Stage 2: Architecture Design ---
        if context.architecture is None:
            if _is_cancelled():
                return _abort_cancelled()
            arch_res = _run_stage(
                WorkflowState.ARCHITECTURE_DESIGN,
                AgentRole.ARCHITECTURE,
                "Design system architecture",
                "architecture.json",
            )
            if arch_res is None:
                return _fail("Architecture design failed.")
            context.architecture = ArchitectureSpecification.model_validate(arch_res.output.model_dump())

        # --- Stage 3: Code Generation (Optional Human Approval Gate) ---
        if context.generated_artifacts is None:
            if _is_cancelled():
                return _abort_cancelled()
            code_gate = _check_approval_gate(
                stage=WorkflowState.CODE_GENERATION,
                action_type="generate_workspace_files",
                requested_by=AgentRole.CODING.value,
                reason="Approve writing generated source files into isolated project workspace.",
                payload={
                    "stage": WorkflowState.CODE_GENERATION.value,
                    "files_affected": [item.relative_path for item in context.architecture.file_manifest],
                },
            )
            if code_gate == "PAUSED":
                return _pause_for_approval_summary()
            if code_gate == "REJECTED":
                self.cancel_workflow(project_id, workflow.id, reason="Code generation rejected by human approver.")
                return _abort_cancelled()
            if code_gate == "EXPIRED":
                return _fail("Code generation approval expired or failed checksum validation.")

            code_res = _run_stage(
                WorkflowState.CODE_GENERATION,
                AgentRole.CODING,
                "Generate application source files",
                "generated_artifacts.json",
            )
            if code_res is None:
                return _fail("Code generation failed.")
            context.generated_artifacts = GeneratedProjectArtifacts.model_validate(code_res.output.model_dump())

        # --- Stage 4 & Bounded Debug/Retest Loop ---
        run_number = len(context.test_history)
        while True:
            if _is_cancelled():
                return _abort_cancelled()

            # Check whether a previous run already failed, incremented retry_count, and paused before Debugging
            pending_debug_on_resume = (
                context.test_report is not None
                and not context.test_report.success
                and context.retry_count > len(context.debugging_history)
            )

            if not pending_debug_on_resume:
                if context.test_report is not None and context.test_report.success:
                    break

                run_number += 1
                test_state = WorkflowState.RETESTING if context.is_retest else WorkflowState.TESTING
                self.event_repo.create_event(
                    project_id=project_id,
                    workflow_id=workflow.id,
                    event_type="testing.started",
                    source="testing_agent",
                    message=f"Starting test run #{run_number}.",
                    payload={"run_number": run_number, "is_retest": context.is_retest},
                )
                test_res = _run_stage(
                    test_state,
                    AgentRole.TESTING,
                    f"Execute test suite (Run #{run_number})",
                    f"test_report_run_{run_number}.json",
                    retry_attempt=context.retry_count,
                )
                if test_res is None:
                    return _fail(f"Testing execution errored on run #{run_number}.")

                report = TestExecutionReport.model_validate(test_res.output.model_dump())
                context.test_report = report
                context.test_history.append(report)

                # Persist permanent TestReport row (earlier failures are never erased)
                self.event_repo.create_test_report(
                    project_id=project_id,
                    workflow_id=workflow.id,
                    run_number=run_number,
                    success=report.success,
                    exit_code=report.exit_code,
                    total_tests=report.total_tests,
                    passed_tests=report.passed_tests,
                    failed_tests=report.failed_tests,
                    duration_seconds=report.duration_seconds,
                    failures=[f.model_dump() for f in report.failures],
                    raw_output=report.raw_output,
                )

                self.event_repo.create_event(
                    project_id=project_id,
                    workflow_id=workflow.id,
                    event_type="test_passed" if report.success else "test_failed",
                    level=EventLevel.INFO.value if report.success else EventLevel.WARNING.value,
                    source="testing_agent",
                    message=f"Test run #{run_number}: passed={report.passed_tests}, failed={report.failed_tests}.",
                )

                if report.success:
                    break

                # Tests failed: enforce bounded retry limit
                if context.retry_count >= context.max_retries:
                    return _fail(
                        f"Tests failed after exhausting maximum debugging retries ({context.max_retries})."
                    )

                if _is_cancelled():
                    return _abort_cancelled()

                context.retry_count += 1
                self.workflow_repo.update_state(
                    workflow_id=workflow.id,
                    current_state=context.current_state,
                    retry_count=context.retry_count,
                    project_id=project_id,
                )

            assert context.test_report is not None
            debug_gate = _check_approval_gate(
                stage=WorkflowState.DEBUGGING,
                action_type=f"apply_debug_patch_cycle_{context.retry_count}",
                requested_by=AgentRole.DEBUGGING.value,
                reason=f"Approve diagnostic patch cycle {context.retry_count} of {context.max_retries} for failing tests.",
                payload={
                    "stage": WorkflowState.DEBUGGING.value,
                    "iteration": context.retry_count,
                    "failed_tests": context.test_report.failed_tests,
                    "files_affected": sorted({f.file for f in context.test_report.failures}),
                },
            )
            if debug_gate == "PAUSED":
                return _pause_for_approval_summary()
            if debug_gate == "REJECTED":
                self.cancel_workflow(
                    project_id,
                    workflow.id,
                    reason=f"Debugging patch cycle {context.retry_count} rejected by human approver.",
                )
                return _abort_cancelled()
            if debug_gate == "EXPIRED":
                return _fail(
                    f"Debugging patch cycle {context.retry_count} approval expired or failed checksum validation."
                )

            self.event_repo.create_event(
                project_id=project_id,
                workflow_id=workflow.id,
                event_type="debugging_started",
                level=EventLevel.WARNING.value,
                source="orchestrator",
                message=f"Initiating debug cycle {context.retry_count} of {context.max_retries}.",
            )

            debug_res = _run_stage(
                WorkflowState.DEBUGGING,
                AgentRole.DEBUGGING,
                f"Diagnose and patch test failures (Cycle {context.retry_count})",
                f"debug_report_cycle_{context.retry_count}.json",
                retry_attempt=context.retry_count,
            )
            if debug_res is None:
                return _fail(f"Debugging agent failed on cycle {context.retry_count}.")

            debug_report = DebuggingReport.model_validate(debug_res.output.model_dump())
            context.debugging_history.append(debug_report)
            self.event_repo.create_event(
                project_id=project_id,
                workflow_id=workflow.id,
                event_type="debugging.completed",
                source="debugging_agent",
                message=f"Debugging cycle {context.retry_count} finished with status '{debug_report.status}'.",
                payload={
                    "iteration": context.retry_count,
                    "status": debug_report.status,
                    "modified_files": debug_report.modified_files,
                },
            )
            if debug_report.status == "UNRESOLVABLE":
                return _fail(
                    f"Debugging agent reported failures unresolvable on cycle {context.retry_count}."
                )

            context.is_retest = True

        # --- Stage 6: Documentation Generation ---
        if context.documentation is None:
            if _is_cancelled():
                return _abort_cancelled()
            doc_res = _run_stage(
                WorkflowState.DOCUMENTATION,
                AgentRole.DOCUMENTATION,
                "Generate project documentation and README.md",
                "documentation.json",
            )
            if doc_res is None:
                return _fail("Documentation generation failed.")
            context.documentation = ProjectDocumentation.model_validate(doc_res.output.model_dump())

        # --- Terminal Completion ---
        self._transition(context, WorkflowState.COMPLETED)
        self.event_repo.create_event(
            project_id=project_id,
            workflow_id=workflow.id,
            event_type="workflow_completed",
            message=f"Workflow completed cleanly in {round(time.perf_counter() - start_time, 2)}s.",
        )

        return WorkflowSummary(
            project_id=project_id,
            workflow_id=workflow.id,
            final_state=WorkflowState.COMPLETED,
            completed_stages=completed_stages,
            debug_retries_used=context.retry_count,
            total_tests_run=len(context.test_history),
            tests_passed=True,
            total_token_usage=total_tokens,
            duration_seconds=round(time.perf_counter() - start_time, 4),
            is_mock=self.llm_provider.is_mock,
            generated_files=[item.relative_path for item in context.generated_artifacts.manifest],
            error_message=None,
        )

    def _transition(
        self,
        context: ProjectContext,
        target_state: WorkflowState,
        error_message: Optional[str] = None,
    ) -> None:
        validate_transition(context.current_state, target_state)
        previous_state = context.current_state
        context.current_state = target_state

        self.workflow_repo.update_state(
            workflow_id=context.workflow_id,
            current_state=target_state,
            status=target_state.value,
            retry_count=context.retry_count,
            error_message=error_message,
            project_id=context.project_id,
        )
        self.project_repo.update(
            project_id=context.project_id,
            status=target_state.value,
            error_message=error_message,
        )
        if previous_state != target_state:
            self.event_repo.create_event(
                project_id=context.project_id,
                workflow_id=context.workflow_id,
                event_type="workflow_state_changed",
                message=f"State transitioned: {previous_state.value} -> {target_state.value}",
                payload={"old_state": previous_state.value, "new_state": target_state.value},
            )
