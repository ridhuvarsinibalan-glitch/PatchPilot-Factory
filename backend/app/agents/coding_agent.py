"""Coding Agent: generates structured project files inside the isolated workspace."""

import ast
import json
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Set, Tuple, Type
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

        prepared_files, syntax_errors = self._prepare_and_validate_bundle(bundle)
        if syntax_errors:
            raise AgentOutputValidationError(
                f"Generated Python files contain syntax errors: {'; '.join(syntax_errors)}"
            )

        required_manifest_paths = {
            self._normalize_relative_path(item.relative_path)
            for item in context.architecture.file_manifest
        }
        generated_paths = {norm_path for norm_path, _ in prepared_files}
        missing_manifest_files = sorted(required_manifest_paths - generated_paths)
        if missing_manifest_files:
            raise AgentOutputValidationError(
                "Generated output is missing required architecture manifest files: "
                + ", ".join(missing_manifest_files)
            )

        written_items: List[GeneratedFileItem] = []
        created_in_batch: List[str] = []
        backups_to_restore: List[Tuple[str, str]] = []
        existing_before: Set[str] = set(
            self.execution_service.list_files(context.project_id, self.role)
        )

        try:
            for norm_path, content in prepared_files:
                outcome = self.execution_service.write_file(
                    context.project_id,
                    self.role,
                    norm_path,
                    content,
                    overwrite=True,
                    backup_if_exists=True,
                )
                if norm_path not in existing_before:
                    created_in_batch.append(outcome.relative_path)
                elif outcome.backup_path:
                    backups_to_restore.append((outcome.relative_path, outcome.backup_path))

                written_items.append(
                    GeneratedFileItem(
                        relative_path=outcome.relative_path,
                        size_bytes=outcome.size_bytes,
                        line_count=outcome.line_count,
                    )
                )
        except Exception:
            self._rollback_partial_writes(
                context.project_id, created_in_batch, backups_to_restore
            )
            raise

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

    @staticmethod
    def _normalize_relative_path(raw_path: str) -> str:
        normalized = raw_path.strip().replace("\\", "/")
        while normalized.startswith("./"):
            normalized = normalized[2:]
        return normalized

    def _prepare_and_validate_bundle(
        self, bundle: CodeGenerationBundle
    ) -> Tuple[List[Tuple[str, str]], List[str]]:
        prepared: List[Tuple[str, str]] = []
        seen_paths: Set[str] = set()
        syntax_errors: List[str] = []

        for file_item in bundle.files:
            raw = file_item.relative_path.strip()
            norm_path = self._normalize_relative_path(raw)
            pure = PurePosixPath(norm_path)
            if (
                not norm_path
                or "\0" in raw
                or Path(raw).is_absolute()
                or Path(raw).drive
                or norm_path.startswith("/")
                or ".." in pure.parts
                or (pure.parts and pure.parts[0] == ".patchpilot")
            ):
                raise AgentOutputValidationError(
                    f"Unsafe or invalid generated file path: '{file_item.relative_path}'."
                )
            if norm_path in seen_paths:
                raise AgentOutputValidationError(
                    f"Duplicate generated file path in bundle: '{norm_path}'."
                )
            seen_paths.add(norm_path)

            if norm_path.endswith(".py"):
                try:
                    ast.parse(file_item.content, filename=norm_path)
                except SyntaxError as syn_err:
                    syntax_errors.append(
                        f"{norm_path}:{syn_err.lineno}: {syn_err.msg}"
                    )

            prepared.append((norm_path, file_item.content))

        return prepared, syntax_errors

    def _rollback_partial_writes(
        self,
        project_id: str,
        created_in_batch: List[str],
        backups_to_restore: List[Tuple[str, str]],
    ) -> None:
        workspace_service = getattr(self.execution_service, "workspace_service", None)
        if workspace_service is None:
            return
        try:
            ws_root = workspace_service.get_project_workspace(project_id)
        except Exception:
            return

        for rel_path in created_in_batch:
            try:
                target = workspace_service.resolve_safe_path(project_id, rel_path)
                if target.exists() and target.is_file():
                    target.unlink()
            except Exception:
                self.logger.warning("Failed to remove partial file '%s' during rollback.", rel_path)

        for rel_path, backup_rel in backups_to_restore:
            try:
                target = workspace_service.resolve_safe_path(project_id, rel_path)
                backup_file = (ws_root / backup_rel).resolve()
                backup_file.relative_to(ws_root)
                if backup_file.exists():
                    target.write_text(backup_file.read_text(encoding="utf-8"), encoding="utf-8")
            except Exception:
                self.logger.warning("Failed to restore backup for '%s' during rollback.", rel_path)
