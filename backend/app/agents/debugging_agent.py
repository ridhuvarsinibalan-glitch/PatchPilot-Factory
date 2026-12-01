"""Debugging Agent: analyzes real test failures and applies tracked workspace patches."""

import ast
import json
from typing import Any, Dict, List, Tuple, Type
from pydantic import BaseModel, Field

from app.agents.base import (
    AgentInputValidationError,
    AgentOutputValidationError,
    BaseAgent,
)
from app.agents.context import ProjectContext
from app.schemas.enums import AgentRole, WorkflowState
from app.schemas.handoffs import DebuggingReport, PatchPlanItem

DEBUGGING_SYSTEM_PROMPT = """You are the Debugging Agent in PatchPilot Factory.
Analyze the failing TestExecutionReport and relevant source files, identify the root cause,
and emit a DebugPatchBundle JSON object containing targeted fixes.
- Make minimal, surgical corrections.
- Never remove or weaken tests merely to make them pass unless a test itself has a syntax/import bug.
- Return complete updated file content for modified files."""


class PatchEditItem(BaseModel):
    relative_path: str = Field(..., min_length=1)
    diagnosis: str
    proposed_fix: str
    updated_content: str


class DebugPatchBundle(BaseModel):
    root_cause_analysis: str
    patches: List[PatchEditItem] = Field(default_factory=list)
    status: str = Field(default="PATCH_APPLIED")


class DebuggingAgent(BaseAgent[DebuggingReport]):
    """Analyzes genuine test failures and writes backed-up patches via ExecutionInterface."""

    @property
    def agent_id(self) -> str:
        return "debugging_agent"

    @property
    def agent_name(self) -> str:
        return "Self-Healing Debugging Agent"

    @property
    def role(self) -> AgentRole:
        return AgentRole.DEBUGGING

    @property
    def description(self) -> str:
        return "Diagnoses real test failures and applies controlled, backed-up source patches."

    @property
    def stage(self) -> str:
        return WorkflowState.DEBUGGING.value

    @property
    def output_schema(self) -> Type[DebuggingReport]:
        return DebuggingReport

    def validate_inputs(self, context: ProjectContext) -> Dict[str, Any]:
        meta = super().validate_inputs(context)
        if context.test_report is None:
            raise AgentInputValidationError("DebuggingAgent requires upstream TestExecutionReport.")
        if context.test_report.success:
            raise AgentInputValidationError(
                "DebuggingAgent invoked on passing TestExecutionReport; no failures to debug."
            )
        if context.retry_count < 1 or context.retry_count > min(context.max_retries, 3):
            raise AgentInputValidationError(
                f"Invalid debugging retry_count={context.retry_count} (max={context.max_retries})."
            )
        if self.execution_service is None:
            raise AgentInputValidationError("DebuggingAgent requires an injected ExecutionInterface.")
        meta["failed_tests"] = context.test_report.failed_tests
        meta["iteration"] = context.retry_count
        return meta

    def execute_core(
        self, context: ProjectContext
    ) -> Tuple[DebuggingReport, int, Dict[str, Any]]:
        assert context.test_report is not None
        assert self.execution_service is not None

        workspace_files = self.execution_service.list_files(context.project_id, self.role)
        # Read existing source files for real context (bounded to avoid bloat)
        file_snapshots: Dict[str, str] = {}
        for rel_path in workspace_files[:15]:
            if rel_path.endswith((".py", ".txt", ".json", ".md")):
                content = self.execution_service.read_file(context.project_id, self.role, rel_path)
                file_snapshots[rel_path] = content[:4000]

        user_prompt = (
            f"Debug Iteration: {context.retry_count} of {context.max_retries}\n"
            f"Failed Test Report:\n{json.dumps(context.test_report.model_dump(), indent=2)}\n\n"
            f"Workspace Files:\n{json.dumps(file_snapshots, indent=2)}"
        )

        llm_res = self.llm_provider.generate_structured(
            system_prompt=DEBUGGING_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=DebugPatchBundle,
            temperature=0.1,
        )
        bundle = DebugPatchBundle.model_validate(llm_res.parsed_data)

        patch_plan: List[PatchPlanItem] = []
        modified_files: List[str] = []
        backups_created: List[str] = []

        for patch in bundle.patches:
            if patch.relative_path.endswith(".py"):
                try:
                    ast.parse(patch.updated_content, filename=patch.relative_path)
                except SyntaxError as syn_err:
                    raise AgentOutputValidationError(
                        f"Proposed patch for {patch.relative_path} has syntax error at line {syn_err.lineno}: {syn_err.msg}"
                    ) from syn_err

            # Never silently overwrite existing files: always create backup before writing
            outcome = self.execution_service.write_file(
                context.project_id,
                self.role,
                patch.relative_path,
                patch.updated_content,
                overwrite=True,
                backup_if_exists=True,
            )
            modified_files.append(outcome.relative_path)
            if outcome.backup_path:
                backups_created.append(outcome.backup_path)

            patch_plan.append(
                PatchPlanItem(
                    file_path=outcome.relative_path,
                    diagnosis=patch.diagnosis,
                    proposed_fix=patch.proposed_fix,
                )
            )

        status_value = bundle.status
        if not modified_files and status_value == "PATCH_APPLIED":
            status_value = "UNRESOLVABLE"

        report = DebuggingReport(
            iteration=context.retry_count,
            failures_analyzed=context.test_report.failed_tests,
            root_cause_analysis=bundle.root_cause_analysis,
            patch_plan=patch_plan,
            modified_files=modified_files,
            status=status_value,
        )
        metadata = {
            "model": llm_res.model_name,
            "is_mock": llm_res.is_mock,
            "modified_files": modified_files,
            "backups_created": backups_created,
            "status": status_value,
        }
        return report, llm_res.token_usage, metadata
