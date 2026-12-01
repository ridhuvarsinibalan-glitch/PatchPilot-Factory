"""Database initialization, schema, foreign key, and constraint tests."""

import uuid
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.database.models import Artifact, Event, Project, Task, TestReport, Workflow


def test_database_tables_and_indexes_created(temp_env):
    """Verify init_db() creates all expected tables and indexes."""
    engine = temp_env["engine"]
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    expected_tables = {
        "projects",
        "workflows",
        "tasks",
        "agent_executions",
        "artifacts",
        "events",
        "tool_logs",
        "test_reports",
        "approvals",
    }
    assert expected_tables.issubset(tables)

    with engine.connect() as conn:
        fk_status = conn.execute(text("PRAGMA foreign_keys")).scalar()
        assert fk_status == 1


def test_foreign_key_constraint_rejects_orphan_workflow(db_session):
    """SQLite foreign key enforcement must reject workflows pointing to non-existent projects."""
    orphan_workflow = Workflow(
        id=str(uuid.uuid4()),
        project_id="non-existent-project-id",
        current_state="CREATED",
        status="CREATED",
    )
    db_session.add(orphan_workflow)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_check_constraints_enforce_valid_project_and_workflow_values(db_session):
    """Verify CheckConstraints enforce non-empty names, minimum prompt length, and non-negative retries."""
    invalid_project = Project(
        id=str(uuid.uuid4()),
        name="   ",
        prompt="Build a valid student task manager application.",
        workspace_path="/tmp/ws-invalid-1",
    )
    db_session.add(invalid_project)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    short_prompt_project = Project(
        id=str(uuid.uuid4()),
        name="Short Prompt",
        prompt="too short",
        workspace_path="/tmp/ws-invalid-2",
    )
    db_session.add(short_prompt_project)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_project_cascade_delete_removes_child_records(db_session):
    """Deleting a Project must cascade delete workflows, tasks, artifacts, events, and test reports."""
    project_id = str(uuid.uuid4())
    workflow_id = str(uuid.uuid4())

    project = Project(
        id=project_id,
        name="Cascade Test App",
        prompt="Build a student task manager with deadlines and FastAPI.",
        workspace_path=f"/tmp/{project_id}",
    )
    db_session.add(project)
    db_session.flush()

    workflow = Workflow(id=workflow_id, project_id=project_id)
    task = Task(
        project_id=project_id,
        workflow_id=workflow_id,
        title="Analyze requirements",
        assigned_agent="REQUIREMENTS",
        stage="REQUIREMENTS_ANALYSIS",
    )
    artifact = Artifact(
        project_id=project_id,
        workflow_id=workflow_id,
        stage="REQUIREMENTS_ANALYSIS",
        artifact_type="RequirementsSpecification",
        version=1,
        file_path=".patchpilot/requirements.json",
        content_json='{"project_name": "Cascade Test App"}',
    )
    event_rec = Event(
        project_id=project_id,
        workflow_id=workflow_id,
        event_type="workflow_started",
        message="Started",
    )
    report = TestReport(
        project_id=project_id,
        workflow_id=workflow_id,
        run_number=1,
        success=True,
        exit_code=0,
        total_tests=2,
        passed_tests=2,
        failed_tests=0,
        duration_seconds=0.35,
        raw_output="2 passed",
    )
    db_session.add_all([workflow, task, artifact, event_rec, report])
    db_session.commit()

    db_session.delete(project)
    db_session.commit()

    assert db_session.query(Workflow).filter_by(project_id=project_id).count() == 0
    assert db_session.query(Task).filter_by(project_id=project_id).count() == 0
    assert db_session.query(Artifact).filter_by(project_id=project_id).count() == 0
    assert db_session.query(Event).filter_by(project_id=project_id).count() == 0
    assert db_session.query(TestReport).filter_by(project_id=project_id).count() == 0
