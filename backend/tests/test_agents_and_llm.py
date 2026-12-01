"""Offline unit tests for BaseAgent, LLM providers, RBAC execution service, and all 6 agents."""

import json
import uuid
import pytest

from app.agents import (
    ArchitectureAgent,
    CodingAgent,
    DebuggingAgent,
    DocumentationAgent,
    ProjectContext,
    RequirementsAgent,
    TestingAgent,
)
from app.core.exceptions import WorkspaceSecurityError
from app.llm import (
    GeminiLLMProvider,
    LLMConfigurationError,
    LLMProviderError,
    MockLLMProvider,
)
from app.llm.gemini_provider import clean_schema_for_gemini
from app.schemas.enums import AgentRole, TaskStatus
from app.schemas.handoffs import (
    ArchitectureSpecification,
    GeneratedProjectArtifacts,
    RequirementsSpecification,
    TestExecutionReport,
)
from app.services.execution_service import ToolPermissionError, WorkspaceExecutionService


def _make_context(workspace_service, project_id: str | None = None) -> ProjectContext:
    pid = project_id or str(uuid.uuid4())
    ws_path = workspace_service.initialize_workspace(pid)
    return ProjectContext(
        project_id=pid,
        workflow_id=str(uuid.uuid4()),
        project_name="Task App",
        user_prompt="Build a student task manager with deadlines and automated tests.",
        target_stack="fastapi_sqlite",
        workspace_path=ws_path,
    )


def test_mock_llm_provider_flags_mock_and_rejects_malformed_json():
    """Verify MockLLMProvider flags is_mock=True and validates JSON/Pydantic strictly."""
    mock_ok = MockLLMProvider()
    res = mock_ok.generate_structured(
        system_prompt="sys",
        user_prompt="Build a task app",
        response_schema=RequirementsSpecification,
    )
    assert res.is_mock is True
    assert res.model_name == "deterministic-mock-v1"

    bad_json_provider = MockLLMProvider(responses={"RequirementsSpecification": "{not-valid-json"})
    req_agent = RequirementsAgent(bad_json_provider)
    # Build minimal dummy context via temp Path without touching disk
    from pathlib import Path

    ctx = ProjectContext(
        project_id="p1",
        workflow_id="w1",
        project_name="Bad",
        user_prompt="Build a student task application.",
        workspace_path=Path("."),
    )
    run_res = req_agent.run(ctx)
    assert run_res.status == TaskStatus.FAILED
    assert "malformed JSON" in (run_res.error_message or "")


def test_gemini_provider_configuration_guard_and_schema_cleaner():
    """Verify GeminiLLMProvider rejects placeholder keys cleanly and sanitizes Pydantic schemas."""
    provider = GeminiLLMProvider(api_key="your_gemini_api_key_here")
    with pytest.raises(LLMConfigurationError):
        provider.generate_structured(
            system_prompt="sys",
            user_prompt="prompt",
            response_schema=RequirementsSpecification,
        )

    cleaned = clean_schema_for_gemini(RequirementsSpecification.model_json_schema(), is_root=True)
    assert cleaned["type"] == "OBJECT"
    assert "functional_requirements" in cleaned["properties"]


def test_execution_service_rbac_and_backup_safety(workspace_service):
    """Verify dispatcher/execution RBAC, command allowlisting, traversal guard, and backups."""
    pid = str(uuid.uuid4())
    ws = workspace_service.initialize_workspace(pid)
    exec_svc = WorkspaceExecutionService(workspace_service=workspace_service)

    # Requirements & Architecture cannot access filesystem or commands
    with pytest.raises(ToolPermissionError):
        exec_svc.write_file(pid, AgentRole.REQUIREMENTS, "a.py", "print(1)")
    with pytest.raises(ToolPermissionError):
        exec_svc.read_file(pid, AgentRole.ARCHITECTURE, "a.py")

    # Coding cannot run terminal commands
    with pytest.raises(ToolPermissionError):
        exec_svc.run_test_command(pid, AgentRole.CODING, ["pytest"])

    # Documentation can only write README.md or docs/*
    with pytest.raises(ToolPermissionError):
        exec_svc.write_file(pid, AgentRole.DOCUMENTATION, "main.py", "hack")
    doc_out = exec_svc.write_file(pid, AgentRole.DOCUMENTATION, "README.md", "# Docs")
    assert doc_out.relative_path == "README.md"

    # Debugging creates backup instead of silently overwriting existing file
    exec_svc.write_file(pid, AgentRole.CODING, "app.py", "x = 1\n")
    patch_out = exec_svc.write_file(
        pid, AgentRole.DEBUGGING, "app.py", "x = 2\n", backup_if_exists=True
    )
    assert patch_out.backup_path is not None
    assert (ws / patch_out.backup_path).read_text(encoding="utf-8") == "x = 1\n"

    # Arbitrary commands and shell metacharacters are blocked for TestingAgent
    with pytest.raises(WorkspaceSecurityError):
        exec_svc.run_test_command(pid, AgentRole.TESTING, ["cmd.exe", "/c", "dir"])
    with pytest.raises(WorkspaceSecurityError):
        exec_svc.run_test_command(pid, AgentRole.TESTING, ["pytest", "&&", "whoami"])

    # Path traversal blocked
    with pytest.raises(WorkspaceSecurityError):
        exec_svc.write_file(pid, AgentRole.CODING, "../../outside.py", "x=1")


def test_base_agent_input_and_output_validation_and_error_handling(workspace_service):
    """Verify BaseAgent validates upstream inputs, outputs, timing, and error propagation."""
    ctx = _make_context(workspace_service)
    mock_llm = MockLLMProvider()

    # ArchitectureAgent fails input validation when requirements are missing
    arch_agent = ArchitectureAgent(mock_llm)
    res_missing = arch_agent.run(ctx)
    assert res_missing.status == TaskStatus.FAILED
    assert "RequirementsSpecification" in (res_missing.error_message or "")
    assert res_missing.output is None

    # Provider failure propagates honestly as FAILED (never fabricated success)
    failing_llm = MockLLMProvider(
        responses={"RequirementsSpecification": LLMProviderError("Simulated outage")}
    )
    req_agent = RequirementsAgent(failing_llm)
    res_err = req_agent.run(ctx)
    assert res_err.status == TaskStatus.FAILED
    assert "Simulated outage" in (res_err.error_message or "")


def test_all_six_agents_individual_execution_offline(workspace_service):
    """Verify each of the 6 specialized agents executes its contract cleanly offline."""
    ctx = _make_context(workspace_service)
    mock_llm = MockLLMProvider()
    exec_svc = WorkspaceExecutionService(workspace_service=workspace_service)

    # 1. RequirementsAgent
    req_res = RequirementsAgent(mock_llm).run(ctx)
    assert req_res.status == TaskStatus.COMPLETED
    ctx.requirements = RequirementsSpecification.model_validate(req_res.output.model_dump())

    # 2. ArchitectureAgent
    arch_res = ArchitectureAgent(mock_llm).run(ctx)
    assert arch_res.status == TaskStatus.COMPLETED
    ctx.architecture = ArchitectureSpecification.model_validate(arch_res.output.model_dump())

    # 3. CodingAgent
    code_res = CodingAgent(mock_llm, exec_svc).run(ctx)
    assert code_res.status == TaskStatus.COMPLETED
    ctx.generated_artifacts = GeneratedProjectArtifacts.model_validate(code_res.output.model_dump())
    assert (ctx.workspace_path / "main.py").exists()
    assert (ctx.workspace_path / "test_main.py").exists()

    # 4. TestingAgent (executes real pytest subprocess on generated tmp_path workspace)
    test_res = TestingAgent(mock_llm, exec_svc).run(ctx)
    assert test_res.status == TaskStatus.COMPLETED
    report = TestExecutionReport.model_validate(test_res.output.model_dump())
    assert report.success is True
    assert report.passed_tests == 1
    ctx.test_report = report

    # 5. DebuggingAgent rejects execution when tests already passed
    dbg_reject = DebuggingAgent(mock_llm, exec_svc).run(ctx)
    assert dbg_reject.status == TaskStatus.FAILED

    # Simulate real failure context to test DebuggingAgent individually
    ctx.retry_count = 1
    ctx.test_report = TestExecutionReport(
        success=False,
        exit_code=1,
        total_tests=1,
        passed_tests=0,
        failed_tests=1,
        duration_seconds=0.1,
        failures=[],
        raw_output="1 failed",
    )
    dbg_res = DebuggingAgent(mock_llm, exec_svc).run(ctx)
    assert dbg_res.status == TaskStatus.COMPLETED
    assert "main.py" in dbg_res.output.modified_files
    assert dbg_res.output_metadata["backups_created"]

    # Re-run real pytest and execute 6. DocumentationAgent
    ctx.test_report = report
    doc_res = DocumentationAgent(mock_llm, exec_svc).run(ctx)
    assert doc_res.status == TaskStatus.COMPLETED
    assert (ctx.workspace_path / "README.md").exists()
    readme_text = (ctx.workspace_path / "README.md").read_text(encoding="utf-8")
    assert "PASSED" in readme_text


def test_coding_agent_rejects_broken_python_syntax(workspace_service):
    """Verify CodingAgent detects AST syntax errors in generated Python modules."""
    ctx = _make_context(workspace_service)
    bad_code_llm = MockLLMProvider(
        responses={
            "CodeGenerationBundle": {
                "dependencies_file": "requirements.txt",
                "entry_point": "main.py",
                "files": [
                    {"relative_path": "main.py", "content": "def broken(:\n    pass\n"}
                ],
            }
        }
    )
    exec_svc = WorkspaceExecutionService(workspace_service=workspace_service)
    ctx.requirements = RequirementsSpecification.model_validate(
        RequirementsAgent(bad_code_llm).run(ctx).output.model_dump()
    )
    ctx.architecture = ArchitectureSpecification.model_validate(
        ArchitectureAgent(bad_code_llm).run(ctx).output.model_dump()
    )
    res = CodingAgent(bad_code_llm, exec_svc).run(ctx)
    assert res.status == TaskStatus.FAILED
    assert "syntax errors" in (res.error_message or "")
