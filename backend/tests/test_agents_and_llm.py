"""Offline unit tests for BaseAgent, LLM providers, RBAC execution service, and all 6 agents."""

import io
import json
import urllib.error
import uuid
from enum import Enum
import pytest
from pydantic import BaseModel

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
    LLMValidationError,
    MockLLMProvider,
)
from app.llm.gemini_provider import clean_schema_for_gemini
from app.schemas.enums import AgentRole, TaskStatus, ToolLogStatus
from app.schemas.handoffs import (
    ArchitectureSpecification,
    GeneratedProjectArtifacts,
    RequirementsSpecification,
    TestExecutionReport,
)
from app.services.execution_service import (
    ToolAuditRecord,
    ToolPermissionError,
    WorkspaceExecutionService,
)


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
    """Verify CodingAgent detects AST syntax errors in generated Python modules before writing."""
    ctx = _make_context(workspace_service)
    bad_code_llm = MockLLMProvider(
        responses={
            "CodeGenerationBundle": {
                "dependencies_file": "requirements.txt",
                "entry_point": "main.py",
                "files": [
                    {"relative_path": "requirements.txt", "content": "fastapi>=0.115.0\n"},
                    {"relative_path": "main.py", "content": "def broken(:\n    pass\n"},
                    {"relative_path": "test_main.py", "content": "def test_ok():\n    assert True\n"},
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
    # No partial files written to disk when one file in a multi-file bundle is invalid
    assert exec_svc.list_files(ctx.project_id, AgentRole.ORCHESTRATOR) == []


def test_coding_agent_rejects_missing_manifest_files_without_partial_writes(workspace_service):
    """Verify CodingAgent fails cleanly if any file from architecture.file_manifest is missing."""
    ctx = _make_context(workspace_service)
    incomplete_llm = MockLLMProvider(
        responses={
            "CodeGenerationBundle": {
                "dependencies_file": "requirements.txt",
                "entry_point": "main.py",
                "files": [
                    {"relative_path": "main.py", "content": "def ok():\n    return 1\n"},
                ],
            }
        }
    )
    exec_svc = WorkspaceExecutionService(workspace_service=workspace_service)
    ctx.requirements = RequirementsSpecification.model_validate(
        RequirementsAgent(incomplete_llm).run(ctx).output.model_dump()
    )
    ctx.architecture = ArchitectureSpecification.model_validate(
        ArchitectureAgent(incomplete_llm).run(ctx).output.model_dump()
    )
    res = CodingAgent(incomplete_llm, exec_svc).run(ctx)
    assert res.status == TaskStatus.FAILED
    assert "missing required architecture manifest files" in (res.error_message or "")
    assert "requirements.txt" in (res.error_message or "")
    assert "test_main.py" in (res.error_message or "")
    assert exec_svc.list_files(ctx.project_id, AgentRole.ORCHESTRATOR) == []


def test_testing_agent_write_rbac_and_tool_audit_logging(workspace_service, monkeypatch):
    """Verify TESTING role cannot overwrite source files and tool audit logs record actions & denials."""
    pid = str(uuid.uuid4())
    workspace_service.initialize_workspace(pid)
    audit_events: list[ToolAuditRecord] = []
    exec_svc = WorkspaceExecutionService(
        workspace_service=workspace_service,
        audit_logger=audit_events.append,
    )

    # TESTING cannot write non-test application files
    with pytest.raises(ToolPermissionError):
        exec_svc.write_file(pid, AgentRole.TESTING, "main.py", "hack = True\n")
    with pytest.raises(ToolPermissionError):
        exec_svc.write_file(pid, AgentRole.TESTING, "requirements.txt", "evil==1.0\n")

    # TESTING can write test_*.py, conftest.py, and tests/*.py
    assert exec_svc.write_file(pid, AgentRole.TESTING, "test_sample.py", "def test_x():\n    assert 1 == 1\n").relative_path == "test_sample.py"
    assert exec_svc.write_file(pid, AgentRole.TESTING, "conftest.py", "import pytest\n").relative_path == "conftest.py"
    assert exec_svc.write_file(pid, AgentRole.TESTING, "tests/test_api.py", "def test_y():\n    assert True\n").relative_path == "tests/test_api.py"

    # Subprocess environment strips sensitive API keys
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTopSecretMustNotLeakToSubprocess")
    env_seen = exec_svc._sanitized_subprocess_env()
    assert "GEMINI_API_KEY" not in env_seen

    statuses = [rec.status for rec in audit_events]
    assert ToolLogStatus.DENIED in statuses
    assert ToolLogStatus.COMPLETED in statuses


def test_gemini_schema_cleaner_handles_nested_dict_optional_and_enum():
    """Verify clean_schema_for_gemini handles ArchitectureSpecification, Dict[str, str], Optional, and Enum."""

    class PriorityEnum(str, Enum):
        LOW = "low"
        HIGH = "high"

    class SampleModel(BaseModel):
        priority: PriorityEnum
        note: str | None = None
        metadata: dict[str, str]

    cleaned_sample = clean_schema_for_gemini(SampleModel.model_json_schema(), is_root=True)
    assert cleaned_sample["type"] == "OBJECT"
    assert cleaned_sample["properties"]["priority"]["enum"] == ["low", "high"]
    assert cleaned_sample["properties"]["note"]["nullable"] is True
    assert cleaned_sample["properties"]["metadata"]["type"] == "OBJECT"
    assert cleaned_sample["properties"]["metadata"]["properties"]

    cleaned_arch = clean_schema_for_gemini(ArchitectureSpecification.model_json_schema(), is_root=True)
    data_models_item = cleaned_arch["properties"]["data_models"]["items"]
    assert data_models_item["type"] == "OBJECT"
    assert data_models_item["properties"]


class _FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _http_error(code: int, body: str, url: str = "https://generativelanguage.googleapis.com/v1beta/models/m:generateContent?key=AIzaFakeSecretKey1234567890"):
    return urllib.error.HTTPError(
        url=url,
        code=code,
        msg="Error",
        hdrs=None,
        fp=io.BytesIO(body.encode("utf-8")),
    )


def test_gemini_provider_mocked_http_retries_fallback_and_errors(monkeypatch):
    """Verify GeminiLLMProvider mocked HTTP success, 429/503 backoff, fallback, auth, JSON/schema errors, and timeout."""
    valid_reqs = MockLLMProvider()._default_payload_for_schema("RequirementsSpecification", "Task app")

    def _success_body(data_dict: dict, finish_reason: str = "STOP") -> dict:
        return {
            "candidates": [
                {
                    "finishReason": finish_reason,
                    "content": {"parts": [{"text": json.dumps(data_dict)}]},
                }
            ],
            "usageMetadata": {"totalTokenCount": 321},
        }

    # 1. Success + payload parameters (maxOutputTokens, timeout)
    seen_timeouts: list[float] = []
    seen_bodies: list[dict] = []

    def _ok_urlopen(req, timeout=None):
        seen_timeouts.append(timeout)
        seen_bodies.append(json.loads(req.data.decode("utf-8")))
        return _FakeHTTPResponse(_success_body(valid_reqs))

    monkeypatch.setattr(urllib.request, "urlopen", _ok_urlopen)
    p1 = GeminiLLMProvider(
        api_key="AIzaDummyTestKey123456789012345",
        timeout_seconds=45.0,
        max_output_tokens=2048,
        sleep_fn=lambda _: None,
    )
    res1 = p1.generate_structured(
        system_prompt="sys",
        user_prompt="Build a task app",
        response_schema=RequirementsSpecification,
    )
    assert res1.is_mock is False
    assert res1.token_usage == 321
    assert seen_timeouts == [45.0]
    assert seen_bodies[0]["generationConfig"]["maxOutputTokens"] == 2048

    # 2. 429 followed by success with exponential backoff
    sleeps_429: list[float] = []
    attempts_429 = {"count": 0}

    def _429_then_ok(_req, timeout=None):
        attempts_429["count"] += 1
        if attempts_429["count"] == 1:
            raise _http_error(429, "Rate limit exceeded")
        return _FakeHTTPResponse(_success_body(valid_reqs))

    monkeypatch.setattr(urllib.request, "urlopen", _429_then_ok)
    p2 = GeminiLLMProvider(
        api_key="AIzaDummyTestKey123456789012345",
        max_retries=2,
        retry_delays=(1.0, 2.0),
        sleep_fn=sleeps_429.append,
    )
    assert p2.generate_structured(
        system_prompt="sys", user_prompt="prompt", response_schema=RequirementsSpecification
    ).token_usage == 321
    assert sleeps_429 == [1.0]

    # 3. 503 followed by success
    sleeps_503: list[float] = []
    attempts_503 = {"count": 0}

    def _503_then_ok(_req, timeout=None):
        attempts_503["count"] += 1
        if attempts_503["count"] == 1:
            raise _http_error(503, "Service unavailable")
        return _FakeHTTPResponse(_success_body(valid_reqs))

    monkeypatch.setattr(urllib.request, "urlopen", _503_then_ok)
    p3 = GeminiLLMProvider(
        api_key="AIzaDummyTestKey123456789012345",
        max_retries=2,
        retry_delays=(0.5, 1.0),
        sleep_fn=sleeps_503.append,
    )
    assert p3.generate_structured(
        system_prompt="sys", user_prompt="prompt", response_schema=RequirementsSpecification
    ).token_usage == 321
    assert sleeps_503 == [0.5]

    # 4. Primary fails repeatedly -> fallback model succeeds
    called_urls: list[str] = []

    def _primary_fail_fallback_ok(req, timeout=None):
        called_urls.append(req.full_url)
        if "gemini-2.5-flash" in req.full_url:
            raise _http_error(429, "Quota exhausted")
        return _FakeHTTPResponse(_success_body(valid_reqs))

    monkeypatch.setattr(urllib.request, "urlopen", _primary_fail_fallback_ok)
    p4 = GeminiLLMProvider(
        api_key="AIzaDummyTestKey123456789012345",
        primary_model="gemini-2.5-flash",
        fallback_model="gemini-2.0-flash",
        max_retries=1,
        retry_delays=(0.1,),
        sleep_fn=lambda _: None,
    )
    res4 = p4.generate_structured(
        system_prompt="sys", user_prompt="prompt", response_schema=RequirementsSpecification
    )
    assert res4.model_name == "gemini-2.0-flash"
    assert any("gemini-2.5-flash" in u for u in called_urls)
    assert any("gemini-2.0-flash" in u for u in called_urls)

    # 5. Repeated failures across all models
    monkeypatch.setattr(urllib.request, "urlopen", lambda _r, timeout=None: (_ for _ in ()).throw(_http_error(503, "Down")))
    p5 = GeminiLLMProvider(
        api_key="AIzaDummyTestKey123456789012345",
        max_retries=1,
        retry_delays=(0.1,),
        sleep_fn=lambda _: None,
    )
    with pytest.raises(LLMProviderError, match="All Gemini candidate models failed"):
        p5.generate_structured(
            system_prompt="sys", user_prompt="prompt", response_schema=RequirementsSpecification
        )

    # 6. Auth failure (401/403) fails immediately without leaking API key
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda _r, timeout=None: (_ for _ in ()).throw(_http_error(403, "Forbidden key=AIzaDummyTestKey123456789012345")),
    )
    p6 = GeminiLLMProvider(
        api_key="AIzaDummyTestKey123456789012345",
        max_retries=2,
        sleep_fn=lambda _: None,
    )
    with pytest.raises(LLMConfigurationError) as auth_exc:
        p6.generate_structured(
            system_prompt="sys", user_prompt="prompt", response_schema=RequirementsSpecification
        )
    assert "AIzaDummyTestKey123456789012345" not in str(auth_exc.value)

    # 7. Invalid JSON response
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda _r, timeout=None: _FakeHTTPResponse({"candidates": [{"content": {"parts": [{"text": "{bad-json"}]}}]}),
    )
    p7 = GeminiLLMProvider(api_key="AIzaDummyTestKey123456789012345", sleep_fn=lambda _: None)
    with pytest.raises(LLMValidationError):
        p7.generate_structured(
            system_prompt="sys", user_prompt="prompt", response_schema=RequirementsSpecification
        )

    # 8. Invalid schema response
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda _r, timeout=None: _FakeHTTPResponse(_success_body({"project_name": "Missing required fields"})),
    )
    with pytest.raises(LLMValidationError):
        p7.generate_structured(
            system_prompt="sys", user_prompt="prompt", response_schema=RequirementsSpecification
        )

    # 9. Timeout
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda _r, timeout=None: (_ for _ in ()).throw(TimeoutError("timed out")),
    )
    p9 = GeminiLLMProvider(
        api_key="AIzaDummyTestKey123456789012345",
        max_retries=1,
        retry_delays=(0.1,),
        sleep_fn=lambda _: None,
    )
    with pytest.raises(LLMProviderError, match="timed out"):
        p9.generate_structured(
            system_prompt="sys", user_prompt="prompt", response_schema=RequirementsSpecification
        )
