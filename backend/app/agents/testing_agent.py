"""Testing Agent: ensures tests exist and executes real test commands via ExecutionInterface."""

import json
import re
from typing import Any, Dict, List, Tuple, Type
from pydantic import BaseModel, Field

from app.agents.base import AgentInputValidationError, BaseAgent
from app.agents.context import ProjectContext
from app.schemas.enums import AgentRole, WorkflowState
from app.schemas.handoffs import TestExecutionReport, TestFailureItem

TESTING_SYSTEM_PROMPT = """You are the QA Testing Agent in PatchPilot Factory.
Inspect the generated application requirements and file list and generate a concise
pytest test file inside a TestSuiteBundle JSON object."""


class GeneratedTestFile(BaseModel):
    relative_path: str = Field(default="test_generated.py")
    content: str


class TestSuiteBundle(BaseModel):
    __test__ = False
    files: List[GeneratedTestFile] = Field(..., min_length=1)


class TestingAgent(BaseAgent[TestExecutionReport]):
    """Executes real tests through an injected controlled ExecutionInterface."""

    __test__ = False

    @property
    def agent_id(self) -> str:
        return "testing_agent"

    @property
    def agent_name(self) -> str:
        return "Automated Testing Agent"

    @property
    def role(self) -> AgentRole:
        return AgentRole.TESTING

    @property
    def description(self) -> str:
        return "Discovers or creates tests, runs them via controlled execution, and parses real outcomes."

    @property
    def stage(self) -> str:
        return WorkflowState.TESTING.value

    @property
    def output_schema(self) -> Type[TestExecutionReport]:
        return TestExecutionReport

    def validate_inputs(self, context: ProjectContext) -> Dict[str, Any]:
        meta = super().validate_inputs(context)
        if context.generated_artifacts is None:
            raise AgentInputValidationError("TestingAgent requires GeneratedProjectArtifacts.")
        if self.execution_service is None:
            raise AgentInputValidationError("TestingAgent requires an injected ExecutionInterface.")
        meta["is_retest"] = context.is_retest
        return meta

    def execute_core(
        self, context: ProjectContext
    ) -> Tuple[TestExecutionReport, int, Dict[str, Any]]:
        assert self.execution_service is not None

        existing_files = self.execution_service.list_files(context.project_id, self.role)
        test_files = [f for f in existing_files if self._is_test_file(f)]
        token_usage = 0

        if not test_files:
            # Generate supplemental test suite only when project contains no test files yet
            prompt = (
                f"Existing workspace files: {existing_files}\n"
                f"Requirements:\n{json.dumps(context.requirements.model_dump(), indent=2) if context.requirements else '{}'}"
            )
            llm_res = self.llm_provider.generate_structured(
                system_prompt=TESTING_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=TestSuiteBundle,
                temperature=0.1,
            )
            token_usage += llm_res.token_usage
            bundle = TestSuiteBundle.model_validate(llm_res.parsed_data)
            for test_file in bundle.files:
                outcome = self.execution_service.write_file(
                    context.project_id,
                    self.role,
                    test_file.relative_path,
                    test_file.content,
                    overwrite=True,
                )
                test_files.append(outcome.relative_path)

        cmd_outcome = self.execution_service.run_test_command(
            context.project_id,
            self.role,
            ["pytest", "-v"],
        )

        report = self._parse_pytest_outcome(cmd_outcome.exit_code, cmd_outcome.stdout, cmd_outcome.stderr, cmd_outcome.duration_seconds, cmd_outcome.timed_out)
        metadata = {
            "test_files": test_files,
            "exit_code": cmd_outcome.exit_code,
            "timed_out": cmd_outcome.timed_out,
            "passed_tests": report.passed_tests,
            "failed_tests": report.failed_tests,
            "is_retest": context.is_retest,
        }
        return report, token_usage, metadata

    @staticmethod
    def _is_test_file(relative_path: str) -> bool:
        name = relative_path.split("/")[-1]
        return name.startswith("test_") and name.endswith(".py")

    @staticmethod
    def _parse_pytest_outcome(
        exit_code: int,
        stdout: str,
        stderr: str,
        duration_seconds: float,
        timed_out: bool,
    ) -> TestExecutionReport:
        combined = "\n".join(part for part in (stdout.strip(), stderr.strip()) if part)

        passed_match = re.search(r"(\d+)\s+passed", combined)
        failed_match = re.search(r"(\d+)\s+failed", combined)
        error_match = re.search(r"(\d+)\s+error", combined)

        passed = int(passed_match.group(1)) if passed_match else 0
        failed = int(failed_match.group(1)) if failed_match else 0
        errors = int(error_match.group(1)) if error_match else 0
        total_failures = failed + errors
        total_tests = passed + total_failures

        failures: List[TestFailureItem] = []
        if exit_code != 0:
            # Extract FAILED lines from pytest verbose or short summary
            failed_lines = re.findall(r"FAILED\s+([^\s:]+)::([^\s]+)(?:\s+-\s+(.+))?", combined)
            for file_path, test_name, err_msg in failed_lines:
                failures.append(
                    TestFailureItem(
                        test_name=test_name,
                        file=file_path,
                        failure_type="TestTimeout" if timed_out else "AssertionOrRuntimeError",
                        error_message=err_msg.strip() if err_msg else f"Test failed (exit_code={exit_code})",
                        traceback=combined[-2000:],
                    )
                )
            if not failures:
                failures.append(
                    TestFailureItem(
                        test_name="pytest_suite",
                        file="workspace",
                        failure_type="TestTimeout" if timed_out else "ExecutionError",
                        error_message=f"Test runner exited with code {exit_code}.",
                        traceback=combined[-2000:] or "No output captured.",
                    )
                )

        # Truthfulness guarantee: success ONLY if exit_code == 0, not timed out, and 0 failures
        success = (exit_code == 0) and (not timed_out) and (total_failures == 0)
        return TestExecutionReport(
            success=success,
            exit_code=exit_code,
            total_tests=max(total_tests, len(failures) if not success else total_tests),
            passed_tests=passed,
            failed_tests=max(total_failures, len(failures) if not success else 0),
            duration_seconds=duration_seconds,
            failures=failures,
            raw_output=combined,
        )
