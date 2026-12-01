"""Repository layer CRUD, versioning, and cross-project isolation tests."""

import json
import uuid
import pytest

from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.database.repository import (
    ArtifactRepository,
    EventRepository,
    ProjectRepository,
    TaskRepository,
    WorkflowRepository,
)
from app.schemas.enums import ApprovalStatus, TaskStatus, WorkflowState


def _create_sample_project(repo: ProjectRepository, name: str = "Sample Project") -> str:
    pid = str(uuid.uuid4())
    repo.create(
        project_id=pid,
        name=name,
        prompt="Build a student task management API with deadlines and tests.",
        target_stack="fastapi_sqlite",
        workspace_path=f"/tmp/workspaces/{pid}",
    )
    return pid


def test_project_crud_and_stats(db_session):
    """Verify ProjectRepository create, get, list, update, delete, and stats."""
    proj_repo = ProjectRepository(db_session)
    wf_repo = WorkflowRepository(db_session)

    p1 = _create_sample_project(proj_repo, "Project Alpha")
    p2 = _create_sample_project(proj_repo, "Project Beta")

    fetched = proj_repo.get(p1)
    assert fetched.name == "Project Alpha"

    items, total = proj_repo.list()
    assert total == 2
    assert len(items) == 2

    updated = proj_repo.update(p1, name="Project Alpha v2", status=WorkflowState.COMPLETED.value)
    assert updated.name == "Project Alpha v2"
    assert updated.status == "COMPLETED"

    w1 = wf_repo.create(p1)
    wf_repo.update_state(w1.id, WorkflowState.COMPLETED)
    w2 = wf_repo.create(p2)
    wf_repo.update_state(w2.id, WorkflowState.CODE_GENERATION)

    stats = proj_repo.get_stats()
    assert stats == {
        "total_projects": 2,
        "active_workflows": 1,
        "completed_workflows": 1,
        "failed_workflows": 0,
    }

    proj_repo.delete(p2)
    _, total_after = proj_repo.list()
    assert total_after == 1


def test_cross_project_isolation_in_repositories(db_session):
    """Ensure operations scoped to project_b cannot access or mutate project_a resources."""
    proj_repo = ProjectRepository(db_session)
    wf_repo = WorkflowRepository(db_session)
    task_repo = TaskRepository(db_session)
    artifact_repo = ArtifactRepository(db_session)

    project_a = _create_sample_project(proj_repo, "Project A")
    project_b = _create_sample_project(proj_repo, "Project B")

    wf_a = wf_repo.create(project_a)
    task_a = task_repo.create_task(
        project_id=project_a,
        workflow_id=wf_a.id,
        title="Design Architecture",
        assigned_agent="ARCHITECTURE",
        stage="ARCHITECTURE_DESIGN",
    )

    # Attempting to retrieve Project A's workflow with Project B's ID must fail
    with pytest.raises(ResourceNotFoundError):
        wf_repo.get(wf_a.id, project_id=project_b)

    # Attempting to create a task under Project B referencing Project A's workflow must fail
    with pytest.raises(ResourceNotFoundError):
        task_repo.create_task(
            project_id=project_b,
            workflow_id=wf_a.id,
            title="Cross-tenant task",
            assigned_agent="CODING",
            stage="CODE_GENERATION",
        )

    # Attempting to update Project A's task using Project B's ID must fail
    with pytest.raises(ResourceNotFoundError):
        task_repo.update_task_status(project_b, task_a.id, TaskStatus.COMPLETED)

    # Attempting to store artifact for Project B pointing to Project A's workflow must fail
    with pytest.raises(ResourceNotFoundError):
        artifact_repo.create(
            project_id=project_b,
            workflow_id=wf_a.id,
            stage="REQUIREMENTS_ANALYSIS",
            artifact_type="RequirementsSpecification",
            file_path=".patchpilot/requirements.json",
            content={"project_name": "Wrong"},
        )


def test_artifact_versioning_and_events_ordering(db_session):
    """Verify artifact version increments per stage and events preserve monotonic order."""
    proj_repo = ProjectRepository(db_session)
    wf_repo = WorkflowRepository(db_session)
    artifact_repo = ArtifactRepository(db_session)
    event_repo = EventRepository(db_session)

    pid = _create_sample_project(proj_repo)
    wf = wf_repo.create(pid)

    a1 = artifact_repo.create(
        project_id=pid,
        workflow_id=wf.id,
        stage="TESTING",
        artifact_type="TestExecutionReport",
        file_path=".patchpilot/test_v1.json",
        content={"success": False, "failed_tests": 1},
    )
    a2 = artifact_repo.create(
        project_id=pid,
        workflow_id=wf.id,
        stage="TESTING",
        artifact_type="TestExecutionReport",
        file_path=".patchpilot/test_v2.json",
        content={"success": True, "failed_tests": 0},
    )

    assert a1.version == 1
    assert a2.version == 2
    latest = artifact_repo.get_latest_for_stage(pid, "TESTING")
    assert latest.version == 2
    assert json.loads(latest.content_json)["success"] is True

    e1 = event_repo.create_event(pid, "workflow_started", "Started", workflow_id=wf.id)
    e2 = event_repo.create_event(pid, "agent_started", "Running reqs", workflow_id=wf.id)
    assert e2.id > e1.id

    replay = event_repo.list_events_by_project(pid, after_id=e1.id)
    assert len(replay) == 1
    assert replay[0].event_type == "agent_started"


def test_approval_sha256_integrity_and_single_resolution(db_session):
    """Verify approval records compute SHA-256 payload hashes and prevent double resolution."""
    proj_repo = ProjectRepository(db_session)
    wf_repo = WorkflowRepository(db_session)
    event_repo = EventRepository(db_session)

    pid = _create_sample_project(proj_repo)
    wf = wf_repo.create(pid)

    approval = event_repo.create_approval(
        project_id=pid,
        workflow_id=wf.id,
        stage="ARCHITECTURE_DESIGN",
        action_type="approve_architecture",
        payload={"framework": "fastapi", "database": "sqlite"},
    )
    assert len(approval.payload_hash) == 64
    assert approval.status == ApprovalStatus.PENDING.value

    resolved = event_repo.resolve_approval(approval.id, approved=True, decision_note="Looks good")
    assert resolved.status == ApprovalStatus.APPROVED.value
    assert resolved.resolved_at is not None

    with pytest.raises(ConflictError):
        event_repo.resolve_approval(approval.id, approved=False)


def test_agent_execution_tool_logs_and_test_reports_preserved(db_session):
    """Verify AgentExecution, ToolLog, and multi-run TestReport persistence preserve history."""
    proj_repo = ProjectRepository(db_session)
    wf_repo = WorkflowRepository(db_session)
    task_repo = TaskRepository(db_session)
    event_repo = EventRepository(db_session)

    pid = _create_sample_project(proj_repo)
    wf = wf_repo.create(pid)
    task = task_repo.create_task(
        project_id=pid,
        workflow_id=wf.id,
        title="Run pytest",
        assigned_agent="TESTING",
        stage="TESTING",
    )

    execution = task_repo.create_execution(
        project_id=pid,
        workflow_id=wf.id,
        task_id=task.id,
        agent_name="TESTING",
        stage="TESTING",
        input_summary="workspace path initialized",
    )
    completed_exec = task_repo.complete_execution(
        project_id=pid,
        execution_id=execution.id,
        status=TaskStatus.COMPLETED,
        output_summary="Tests executed",
        token_usage=145,
        duration_seconds=1.25,
    )
    assert completed_exec.token_usage == 145
    assert completed_exec.completed_at is not None

    log = event_repo.create_tool_log(
        project_id=pid,
        workflow_id=wf.id,
        agent_name="REQUIREMENTS",
        tool_name="write_file",
        arguments={"relative_path": "main.py"},
        status="DENIED",
        error_message="RBAC denied write_file for REQUIREMENTS",
    )
    assert log.status == "DENIED"

    r1 = event_repo.create_test_report(
        project_id=pid,
        workflow_id=wf.id,
        run_number=1,
        success=False,
        exit_code=1,
        total_tests=3,
        passed_tests=2,
        failed_tests=1,
        duration_seconds=0.5,
        failures=[{"test_name": "test_create"}],
        raw_output="1 failed, 2 passed",
    )
    r2 = event_repo.create_test_report(
        project_id=pid,
        workflow_id=wf.id,
        run_number=2,
        success=True,
        exit_code=0,
        total_tests=3,
        passed_tests=3,
        failed_tests=0,
        duration_seconds=0.4,
        failures=[],
        raw_output="3 passed",
    )
    reports = event_repo.list_test_reports(pid, workflow_id=wf.id)
    assert [r.run_number for r in reports] == [1, 2]
    assert reports[0].success is False
    assert reports[1].success is True

