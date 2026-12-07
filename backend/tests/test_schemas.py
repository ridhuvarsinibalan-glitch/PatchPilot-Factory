"""Pydantic v2 schema and agent handoff contract validation tests."""

import pytest
from pydantic import ValidationError

from app.schemas.handoffs import (
    ArchitectureSpecification,
    DebuggingReport,
    GeneratedProjectArtifacts,
    ProjectDocumentation,
    RequirementsSpecification,
    TestExecutionReport,
)
from app.schemas.project import ProjectCreate
from app.schemas.workflow import WorkflowCreate, WorkflowCreateRequest


def test_project_create_validation():
    """Verify ProjectCreate rejects empty names and short prompts."""
    valid = ProjectCreate(
        name="  Task App  ",
        prompt="Build a student task manager with deadlines and FastAPI backend.",
    )
    assert valid.name == "Task App"

    with pytest.raises(ValidationError):
        ProjectCreate(name="   ", prompt="Build a student task manager with deadlines.")

    with pytest.raises(ValidationError):
        ProjectCreate(name="Valid", prompt="short")


def test_handoff_contracts_validate_structured_payloads():
    """Verify all 6 Section 3 Pydantic handoff schemas validate cleanly."""
    reqs = RequirementsSpecification(
        project_name="Student Task Manager",
        overview="Task tracking app",
        target_users=["Student"],
        functional_requirements=[
            {"id": "FR-1", "title": "Create Task", "description": "Students can create tasks."}
        ],
    )
    assert reqs.functional_requirements[0].id == "FR-1"

    arch = ArchitectureSpecification(
        architecture_style="Layered REST Service",
        file_manifest=[
            {"relative_path": "main.py", "description": "FastAPI entrypoint", "dependencies": []}
        ],
    )
    assert arch.framework == "fastapi"

    gen = GeneratedProjectArtifacts(
        manifest=[{"relative_path": "main.py", "size_bytes": 1200, "line_count": 45}],
        total_files=1,
        dependencies_file="requirements.txt",
        entry_point="main.py",
    )
    assert gen.total_files == 1

    test_rep = TestExecutionReport(
        success=False,
        exit_code=1,
        total_tests=3,
        passed_tests=2,
        failed_tests=1,
        duration_seconds=0.45,
        failures=[
            {
                "test_name": "test_create_task",
                "file": "test_main.py",
                "line_number": 21,
                "failure_type": "AssertionError",
                "error_message": "assert 422 == 201",
                "traceback": "Traceback...",
            }
        ],
        raw_output="1 failed, 2 passed",
    )
    assert test_rep.failed_tests == 1

    dbg = DebuggingReport(
        iteration=1,
        failures_analyzed=1,
        root_cause_analysis="Missing Optional annotation",
        modified_files=["main.py"],
    )
    assert dbg.status == "PATCH_APPLIED"

    with pytest.raises(ValidationError):
        # Retry iteration > 3 must fail validation
        DebuggingReport(
            iteration=4,
            failures_analyzed=1,
            root_cause_analysis="Too many retries",
        )

    docs = ProjectDocumentation(
        title="Student Task Manager",
        description="Task tracking API",
        architecture_summary="FastAPI + SQLite",
        setup_and_installation="pip install -r requirements.txt",
        running_instructions="uvicorn main:app --reload",
        testing_summary="3 passed",
    )
    assert docs.title == "Student Task Manager"


@pytest.mark.parametrize("valid_retries", [0, 1, 3])
def test_workflow_retry_schema_accepts_valid_bounds(valid_retries: int):
    """Verify WorkflowCreate and WorkflowCreateRequest accept 0, 1, and 3."""
    wf_create = WorkflowCreate(max_retries=valid_retries)
    assert wf_create.max_retries == valid_retries

    wf_req = WorkflowCreateRequest(
        prompt="Build a valid FastAPI service with automated tests.",
        max_retries=valid_retries,
    )
    assert wf_req.max_retries == valid_retries


@pytest.mark.parametrize("invalid_retries", [-1, 4, 5])
def test_workflow_retry_schema_rejects_out_of_bounds(invalid_retries: int):
    """Verify WorkflowCreate and WorkflowCreateRequest reject retries outside 0..3."""
    with pytest.raises(ValidationError):
        WorkflowCreate(max_retries=invalid_retries)

    with pytest.raises(ValidationError):
        WorkflowCreateRequest(
            prompt="Build a valid FastAPI service with automated tests.",
            max_retries=invalid_retries,
        )
