"""Central Orchestrator coordinating the 6-agent SDLC workflow and SQLite persistence."""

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
from app.schemas.enums import AgentRole, EventLevel, TaskStatus, ToolLogStatus, WorkflowState
from app.schemas.handoffs import (
    ArchitectureSpecification,
    DebuggingReport,
    GeneratedProjectArtifacts,
    ProjectDocumentation,
    RequirementsSpecification,
    TestExecutionReport,
)
from app.services.event_bus import WorkflowEventBus, default_event_bus
from app.services.execution_service import ExecutionInterface, WorkspaceExecutionService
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
    ) -> WorkflowSummary:
        """Execute the full SDLC multi-agent pipeline synchronously for a project."""
        start_time = time.perf_counter()
        project = self.project_repo.get(project_id)
        workspace_path = self.workspace_service.initialize_workspace(project_id)

        configured_retries = min(
            max_retries if max_retries is not None else settings.max_debug_retries,
            3,
        )
        if workflow_id is None:
            workflow = self.workflow_repo.create(project_id=project_id, max_retries=configured_retries)
        else:
            workflow = self.workflow_repo.get(workflow_id, project_id=project_id)

        context = ProjectContext(
            project_id=project.id,
            workflow_id=workflow.id,
            project_name=project.name,
            user_prompt=project.prompt,
            target_stack=project.target_stack,
            workspace_path=workspace_path,
            current_state=WorkflowState(workflow.current_state),
            retry_count=workflow.retry_count,
            max_retries=workflow.max_retries,
        )

        completed_stages: List[str] = []
        total_tokens = 0
        task_order = 0

        self.event_repo.create_event(
            project_id=project_id,
            workflow_id=workflow.id,
            event_type="workflow_started",
            message=f"Orchestrator started workflow for '{project.name}'.",
            payload={"max_retries": context.max_retries, "is_mock": self.llm_provider.is_mock},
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

            # Record tool audit summaries if generated/modified files exist
            if "files_written" in result.output_metadata:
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

        # --- Stage 1: Requirements Analysis ---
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

        # --- Stage 3: Code Generation ---
        if _is_cancelled():
            return _abort_cancelled()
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
        run_number = 0
        while True:
            if _is_cancelled():
                return _abort_cancelled()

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
