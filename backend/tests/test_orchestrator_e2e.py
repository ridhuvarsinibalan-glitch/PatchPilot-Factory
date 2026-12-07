"""End-to-end offline orchestration, state machine, repair loop, and persistence tests."""

import threading
import uuid
import pytest

from app.agents import CodeGenerationBundle
from app.database.repository import (
    ArtifactRepository,
    EventRepository,
    ProjectRepository,
    TaskRepository,
    WorkflowRepository,
)
from app.llm import LLMProviderError, MockLLMProvider
from app.orchestrator import InvalidStateTransitionError, WorkflowOrchestrator, validate_transition
from app.schemas.enums import AgentRole, TaskStatus, WorkflowState
from app.services.execution_service import WorkspaceExecutionService


def _create_project(db_session, workspace_service, name: str = "Student Task Manager") -> str:
    pid = str(uuid.uuid4())
    ws_path = workspace_service.initialize_workspace(pid)
    ProjectRepository(db_session).create(
        project_id=pid,
        name=name,
        prompt="Build a student task management application with deadlines and status tracking.",
        target_stack="fastapi_sqlite",
        workspace_path=str(ws_path),
    )
    return pid


def test_state_machine_enforces_valid_transitions_and_rejects_invalid():
    """Verify valid SDLC transitions succeed and invalid/terminal transitions raise errors."""
    validate_transition(WorkflowState.CREATED, WorkflowState.REQUIREMENTS_ANALYSIS)
    validate_transition(WorkflowState.TESTING, WorkflowState.DEBUGGING)
    validate_transition(WorkflowState.DEBUGGING, WorkflowState.RETESTING)
    validate_transition(WorkflowState.RETESTING, WorkflowState.DOCUMENTATION)

    with pytest.raises(InvalidStateTransitionError):
        validate_transition(WorkflowState.CREATED, WorkflowState.DOCUMENTATION)

    with pytest.raises(InvalidStateTransitionError):
        validate_transition(WorkflowState.COMPLETED, WorkflowState.CODE_GENERATION)


def test_orchestrator_end_to_end_happy_path_with_persistence(db_session, workspace_service):
    """Verify complete sequential orchestration with deterministic mocks and real pytest execution."""
    pid = _create_project(db_session, workspace_service)
    mock_llm = MockLLMProvider()
    exec_svc = WorkspaceExecutionService(workspace_service=workspace_service)

    orchestrator = WorkflowOrchestrator(
        db=db_session,
        llm_provider=mock_llm,
        workspace_service=workspace_service,
        execution_service=exec_svc,
    )
    summary = orchestrator.execute_workflow(pid)

    assert summary.final_state == WorkflowState.COMPLETED
    assert summary.tests_passed is True
    assert summary.debug_retries_used == 0
    assert summary.total_tests_run == 1
    assert summary.is_mock is True
    assert summary.completed_stages == [
        "REQUIREMENTS_ANALYSIS",
        "ARCHITECTURE_DESIGN",
        "CODE_GENERATION",
        "TESTING",
        "DOCUMENTATION",
    ]

    # Verify workspace physical artifacts exist
    ws = workspace_service.get_project_workspace(pid)
    assert (ws / "main.py").exists()
    assert (ws / "test_main.py").exists()
    assert (ws / "README.md").exists()
    assert (ws / ".patchpilot" / "requirements.json").exists()
    assert (ws / ".patchpilot" / "architecture.json").exists()

    # Verify SQLite persistence across all entities
    wf = WorkflowRepository(db_session).get(summary.workflow_id, project_id=pid)
    assert wf.status == WorkflowState.COMPLETED.value

    tasks = TaskRepository(db_session).list_by_project(pid, workflow_id=wf.id)
    assert len(tasks) == 5
    assert all(t.status == TaskStatus.COMPLETED.value for t in tasks)

    executions = TaskRepository(db_session).list_executions_by_project(pid, workflow_id=wf.id)
    assert len(executions) == 5

    artifacts = ArtifactRepository(db_session).list_by_project(pid)
    assert len(artifacts) == 5

    reports = EventRepository(db_session).list_test_reports(pid, workflow_id=wf.id)
    assert len(reports) == 1
    assert reports[0].success is True

    events = EventRepository(db_session).list_events_by_project(pid, workflow_id=wf.id)
    event_types = [e.event_type for e in events]
    assert "workflow_started" in event_types
    assert "test_passed" in event_types
    assert "workflow_completed" in event_types


def test_orchestrator_testing_debugging_retesting_repair_loop(db_session, workspace_service):
    """Verify Testing -> Debugging -> Retesting -> Documentation flow preserves failure history."""
    pid = _create_project(db_session, workspace_service, "Repair Loop App")

    # CodingAgent initially writes buggy code that fails real pytest assertion
    buggy_code_bundle = CodeGenerationBundle(
        dependencies_file="requirements.txt",
        entry_point="main.py",
        files=[
            {"relative_path": "requirements.txt", "content": "pytest>=8.0.0\n"},
            {
                "relative_path": "main.py",
                "content": "def add_task(title: str) -> dict:\n    return {'title': title, 'completed': True}\n",
            },
            {
                "relative_path": "test_main.py",
                "content": "from main import add_task\n\ndef test_new_task_is_pending():\n    assert add_task('Homework')['completed'] is False\n",
            },
        ],
    )
    mock_llm = MockLLMProvider(responses={"CodeGenerationBundle": buggy_code_bundle})
    exec_svc = WorkspaceExecutionService(workspace_service=workspace_service)

    orchestrator = WorkflowOrchestrator(
        db=db_session,
        llm_provider=mock_llm,
        workspace_service=workspace_service,
        execution_service=exec_svc,
    )
    summary = orchestrator.execute_workflow(pid)

    assert summary.final_state == WorkflowState.COMPLETED
    assert summary.debug_retries_used == 1
    assert summary.total_tests_run == 2
    assert summary.tests_passed is True
    assert summary.completed_stages == [
        "REQUIREMENTS_ANALYSIS",
        "ARCHITECTURE_DESIGN",
        "CODE_GENERATION",
        "TESTING",
        "DEBUGGING",
        "RETESTING",
        "DOCUMENTATION",
    ]

    # Verify earlier failed TestReport was preserved alongside later passing TestReport
    reports = EventRepository(db_session).list_test_reports(pid, workflow_id=summary.workflow_id)
    assert len(reports) == 2
    assert reports[0].run_number == 1 and reports[0].success is False
    assert reports[1].run_number == 2 and reports[1].success is True

    # Verify backup created by DebuggingAgent before patching main.py
    ws = workspace_service.get_project_workspace(pid)
    backups = list((ws / ".patchpilot" / "backups").glob("*main.py.bak"))
    assert len(backups) == 1
    assert "'completed': True" in backups[0].read_text(encoding="utf-8")


def test_orchestrator_enforces_retry_limit_and_halts_failed(db_session, workspace_service):
    """Verify bounded debugging retry ceiling stops infinite loops and never triggers Documentation."""
    pid = _create_project(db_session, workspace_service, "Unfixable App")

    buggy_bundle = CodeGenerationBundle(
        dependencies_file="requirements.txt",
        entry_point="main.py",
        files=[
            {"relative_path": "requirements.txt", "content": "pytest>=8.0.0\n"},
            {"relative_path": "main.py", "content": "def get_value():\n    return 0\n"},
            {
                "relative_path": "test_main.py",
                "content": "from main import get_value\n\ndef test_val():\n    assert get_value() == 42\n",
            },
        ],
    )
    # Debugging agent keeps applying a still-wrong patch
    still_wrong_patch = {
        "root_cause_analysis": "Attempted fix but still wrong value.",
        "patches": [
            {
                "relative_path": "main.py",
                "diagnosis": "Returned 0",
                "proposed_fix": "Return 1",
                "updated_content": "def get_value():\n    return 1\n",
            }
        ],
        "status": "PATCH_APPLIED",
    }
    mock_llm = MockLLMProvider(
        responses={
            "CodeGenerationBundle": buggy_bundle,
            "DebugPatchBundle": still_wrong_patch,
        }
    )
    exec_svc = WorkspaceExecutionService(workspace_service=workspace_service)

    orchestrator = WorkflowOrchestrator(
        db=db_session,
        llm_provider=mock_llm,
        workspace_service=workspace_service,
        execution_service=exec_svc,
    )
    summary = orchestrator.execute_workflow(pid, max_retries=2)

    assert summary.final_state == WorkflowState.FAILED
    assert summary.debug_retries_used == 2
    assert summary.total_tests_run == 3  # Initial test + 2 retests
    assert summary.tests_passed is False
    assert "DOCUMENTATION" not in summary.completed_stages
    assert "maximum debugging retries (2)" in (summary.error_message or "")

    # README must NOT be generated when workflow failed
    ws = workspace_service.get_project_workspace(pid)
    assert not (ws / "README.md").exists()

    # All 3 failed test reports must be preserved
    reports = EventRepository(db_session).list_test_reports(pid, workflow_id=summary.workflow_id)
    assert len(reports) == 3
    assert all(r.success is False for r in reports)


def test_orchestrator_handles_agent_failure_and_cancellation_and_isolation(
    db_session, workspace_service
):
    """Verify agent failure termination, cooperative cancellation, and cross-project isolation."""
    # 1. Agent Failure handling
    pid_fail = _create_project(db_session, workspace_service, "Failing Arch App")
    fail_llm = MockLLMProvider(
        responses={"ArchitectureSpecification": LLMProviderError("Architecture timeout")}
    )
    summary_fail = WorkflowOrchestrator(
        db=db_session, llm_provider=fail_llm, workspace_service=workspace_service
    ).execute_workflow(pid_fail)
    assert summary_fail.final_state == WorkflowState.FAILED
    assert summary_fail.completed_stages == ["REQUIREMENTS_ANALYSIS"]

    # 2. Cooperative cancellation
    pid_cancel = _create_project(db_session, workspace_service, "Cancelled App")
    cancel_flag = threading.Event()

    def _cancel_after_reqs(_sys, _usr, _idx):
        cancel_flag.set()
        return MockLLMProvider()._default_payload_for_schema("RequirementsSpecification", _usr)

    cancel_llm = MockLLMProvider(call_handlers={"RequirementsSpecification": _cancel_after_reqs})
    summary_cancel = WorkflowOrchestrator(
        db=db_session, llm_provider=cancel_llm, workspace_service=workspace_service
    ).execute_workflow(pid_cancel, cancel_event=cancel_flag)
    assert summary_cancel.final_state == WorkflowState.CANCELLED
    assert summary_cancel.completed_stages == ["REQUIREMENTS_ANALYSIS"]

    # 3. Verify project isolation: tasks and artifacts of pid_fail never bleed into pid_cancel
    tasks_fail = TaskRepository(db_session).list_by_project(pid_fail)
    tasks_cancel = TaskRepository(db_session).list_by_project(pid_cancel)
    assert {t.project_id for t in tasks_fail} == {pid_fail}
    assert {t.project_id for t in tasks_cancel} == {pid_cancel}


@pytest.mark.parametrize(
    ("requested_retries", "expected_effective", "expected_test_runs"),
    [
        (0, 0, 1),
        (1, 1, 2),
        (3, 3, 4),
        (4, 3, 4),
        (5, 3, 4),
    ],
)
def test_orchestrator_retry_boundaries_and_clamping(
    db_session,
    workspace_service,
    requested_retries: int,
    expected_effective: int,
    expected_test_runs: int,
):
    """Verify retry limits 0, 1, 3, 4, 5 are consistently bounded at max 3 in orchestrator and DB."""
    pid = _create_project(db_session, workspace_service, f"Retry Bound {requested_retries}")
    buggy_bundle = CodeGenerationBundle(
        dependencies_file="requirements.txt",
        entry_point="main.py",
        files=[
            {"relative_path": "requirements.txt", "content": "pytest>=8.0.0\n"},
            {"relative_path": "main.py", "content": "def val():\n    return 0\n"},
            {"relative_path": "test_main.py", "content": "from main import val\n\ndef test_v():\n    assert val() == 99\n"},
        ],
    )
    still_wrong_patch = {
        "root_cause_analysis": "Wrong return value",
        "patches": [
            {
                "relative_path": "main.py",
                "diagnosis": "Returned 0",
                "proposed_fix": "Return 1",
                "updated_content": "def val():\n    return 1\n",
            }
        ],
        "status": "PATCH_APPLIED",
    }
    mock_llm = MockLLMProvider(
        responses={"CodeGenerationBundle": buggy_bundle, "DebugPatchBundle": still_wrong_patch}
    )
    orchestrator = WorkflowOrchestrator(
        db=db_session,
        llm_provider=mock_llm,
        workspace_service=workspace_service,
    )
    summary = orchestrator.execute_workflow(pid, max_retries=requested_retries)
    assert summary.final_state == WorkflowState.FAILED
    assert summary.debug_retries_used == expected_effective
    assert summary.total_tests_run == expected_test_runs

    wf = WorkflowRepository(db_session).get(summary.workflow_id, project_id=pid)
    assert wf.max_retries == expected_effective
    assert wf.retry_count == expected_effective

    tool_logs = EventRepository(db_session).list_tool_logs_by_project(pid)
    tool_names = {t.tool_name for t in tool_logs}
    assert {"write_file", "list_files", "run_test_command"}.issubset(tool_names)
