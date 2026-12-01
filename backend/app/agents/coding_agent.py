"""Coding Agent: generates structured project files inside the isolated workspace."""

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
from app.schemas.handoffs import GeneratedFileItem, GeneratedProjectArtifacts

CODING_SYSTEM_PROMPT = """You are the Coding Agent in PatchPilot Factory.
Consume the RequirementsSpecification and ArchitectureSpecification and generate complete,
syntactically valid source files inside a CodeGenerationBundle JSON object.
- Generate complete, runnable code with zero placeholders or TODO stubs.
- Follow the relative paths defined in file_manifest.
- Ensure imports match across modules and dependencies are declared.
- Never include shell escape sequences or unsafe host commands."""


class GeneratedSourceFile(BaseModel):
    """Individual generated file content returned by the LLM before safe workspace write."""

    relative_path: str = Field(..., min_length=1)
    content: str


class CodeGenerationBundle(BaseModel):
    """Structured code payload emitted by the LLM and written via ExecutionInterface."""

    dependencies_file: str = Field(default="requirements.txt")
    entry_point: str = Field(default="main.py")
    files: List[GeneratedSourceFile] = Field(..., min_length=1)


class CodingAgent(BaseAgent[GeneratedProjectArtifacts]):
    """Generates source code files into the isolated workspace without running commands."""

    @property
    def agent_id(self) -> str:
        return "coding_agent"

    @property
    def agent_name(self) -> str:
        return "Software Coding Agent"

    @property
    def role(self) -> AgentRole:
        return AgentRole.CODING

    @property
    def description(self) -> str:
        return "Generates complete source files in the project workspace from architecture specs."

    @property
    def stage(self) -> str:
        return WorkflowState.CODE_GENERATION.value

    @property
    def output_schema(self) -> Type[GeneratedProjectArtifacts]:
        return GeneratedProjectArtifacts

    def validate_inputs(self, context: ProjectContext) -> Dict[str, Any]:
        meta = super().validate_inputs(context)
        if context.requirements is None:
            raise AgentInputValidationError("CodingAgent requires RequirementsSpecification.")
        if context.architecture is None:
            raise AgentInputValidationError("CodingAgent requires ArchitectureSpecification.")
        if self.execution_service is None:
            raise AgentInputValidationError("CodingAgent requires an injected ExecutionInterface.")
        meta["planned_files_count"] = len(context.architecture.file_manifest)
        return meta

    def execute_core(
        self, context: ProjectContext
    ) -> Tuple[GeneratedProjectArtifacts, int, Dict[str, Any]]:
        assert context.requirements is not None
        assert context.architecture is not None
        assert self.execution_service is not None

        user_prompt = (
            f"Requirements:\n{json.dumps(context.requirements.model_dump(), indent=2)}\n\n"
            f"Architecture:\n{json.dumps(context.architecture.model_dump(), indent=2)}"
        )
        llm_res = self.llm_provider.generate_structured(
            system_prompt=CODING_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=CodeGenerationBundle,
            temperature=0.1,
        )
        bundle = CodeGenerationBundle.model_validate(llm_res.parsed_data)

        written_items: List[GeneratedFileItem] = []
        syntax_errors: List[str] = []

        for file_item in bundle.files:
            outcome = self.execution_service.write_file(
                context.project_id,
                self.role,
                file_item.relative_path,
                file_item.content,
                overwrite=True,
                backup_if_exists=False,
            )
            if outcome.relative_path.endswith(".py"):
                try:
                    ast.parse(file_item.content, filename=outcome.relative_path)
                except SyntaxError as syn_err:
                    syntax_errors.append(
                        f"{outcome.relative_path}:{syn_err.lineno}: {syn_err.msg}"
                    )

            written_items.append(
                GeneratedFileItem(
                    relative_path=outcome.relative_path,
                    size_bytes=outcome.size_bytes,
                    line_count=outcome.line_count,
                )
            )

        if syntax_errors:
            raise AgentOutputValidationError(
                f"Generated Python files contain syntax errors: {'; '.join(syntax_errors)}"
            )

        artifacts = GeneratedProjectArtifacts(
            manifest=written_items,
            total_files=len(written_items),
            dependencies_file=bundle.dependencies_file,
            entry_point=bundle.entry_point,
        )
        metadata = {
            "model": llm_res.model_name,
            "is_mock": llm_res.is_mock,
            "files_written": [item.relative_path for item in written_items],
            "total_files": len(written_items),
        }
        return artifacts, llm_res.token_usage, metadata
