"""Documentation Agent: produces ProjectDocumentation and writes verified README.md."""

import json
from typing import Any, Dict, Tuple, Type

from app.agents.base import AgentInputValidationError, BaseAgent
from app.agents.context import ProjectContext
from app.schemas.enums import AgentRole, WorkflowState
from app.schemas.handoffs import ProjectDocumentation

DOCUMENTATION_SYSTEM_PROMPT = """You are the Technical Documentation Agent in PatchPilot Factory.
Consume the actual RequirementsSpecification, ArchitectureSpecification, GeneratedProjectArtifacts,
TestExecutionReport, and DebuggingReport history to generate a truthful ProjectDocumentation JSON object.
- Reflect ONLY features, files, commands, and test counts actually present in the provided artifacts.
- Never claim tests passed if TestExecutionReport.success is false."""


class DocumentationAgent(BaseAgent[ProjectDocumentation]):
    """Generates truthful README.md and structured ProjectDocumentation from verified outputs."""

    @property
    def agent_id(self) -> str:
        return "documentation_agent"

    @property
    def agent_name(self) -> str:
        return "Technical Documentation Agent"

    @property
    def role(self) -> AgentRole:
        return AgentRole.DOCUMENTATION

    @property
    def description(self) -> str:
        return "Generates README.md and ProjectDocumentation reflecting verified workspace outputs."

    @property
    def stage(self) -> str:
        return WorkflowState.DOCUMENTATION.value

    @property
    def output_schema(self) -> Type[ProjectDocumentation]:
        return ProjectDocumentation

    def validate_inputs(self, context: ProjectContext) -> Dict[str, Any]:
        meta = super().validate_inputs(context)
        if context.requirements is None:
            raise AgentInputValidationError("DocumentationAgent requires RequirementsSpecification.")
        if context.architecture is None:
            raise AgentInputValidationError("DocumentationAgent requires ArchitectureSpecification.")
        if context.generated_artifacts is None:
            raise AgentInputValidationError("DocumentationAgent requires GeneratedProjectArtifacts.")
        if context.test_report is None:
            raise AgentInputValidationError("DocumentationAgent requires TestExecutionReport.")
        if self.execution_service is None:
            raise AgentInputValidationError("DocumentationAgent requires ExecutionInterface.")
        meta["test_success"] = context.test_report.success
        return meta

    def execute_core(
        self, context: ProjectContext
    ) -> Tuple[ProjectDocumentation, int, Dict[str, Any]]:
        assert context.requirements is not None
        assert context.architecture is not None
        assert context.generated_artifacts is not None
        assert context.test_report is not None
        assert self.execution_service is not None

        user_prompt = (
            f"Requirements:\n{json.dumps(context.requirements.model_dump(), indent=2)}\n\n"
            f"Architecture:\n{json.dumps(context.architecture.model_dump(), indent=2)}\n\n"
            f"Generated Files:\n{json.dumps(context.generated_artifacts.model_dump(), indent=2)}\n\n"
            f"Latest Test Execution Report:\n{json.dumps(context.test_report.model_dump(exclude={'raw_output'}), indent=2)}\n\n"
            f"Debugging Cycles Executed: {len(context.debugging_history)}"
        )

        llm_res = self.llm_provider.generate_structured(
            system_prompt=DOCUMENTATION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=ProjectDocumentation,
            temperature=0.2,
        )
        doc = ProjectDocumentation.model_validate(llm_res.parsed_data)

        readme_markdown = self._render_readme(doc, context)
        write_outcome = self.execution_service.write_file(
            context.project_id,
            self.role,
            "README.md",
            readme_markdown,
            overwrite=True,
        )

        metadata = {
            "model": llm_res.model_name,
            "is_mock": llm_res.is_mock,
            "readme_path": write_outcome.relative_path,
            "readme_size_bytes": write_outcome.size_bytes,
        }
        return doc, llm_res.token_usage, metadata

    @staticmethod
    def _render_readme(doc: ProjectDocumentation, context: ProjectContext) -> str:
        assert context.generated_artifacts is not None
        assert context.test_report is not None

        file_lines = "\n".join(
            f"- `{f.relative_path}` ({f.line_count} lines, {f.size_bytes} bytes)"
            for f in context.generated_artifacts.manifest
        )
        limitations = (
            "\n".join(f"- {item}" for item in doc.known_limitations)
            if doc.known_limitations
            else "- None reported."
        )
        test_status = "PASSED" if context.test_report.success else "FAILED"
        return (
            f"# {doc.title}\n\n"
            f"{doc.description}\n\n"
            f"## Architecture\n\n{doc.architecture_summary}\n\n"
            f"## Generated Files\n\n{file_lines}\n\n"
            f"## Setup & Installation\n\n```bash\n{doc.setup_and_installation}\n```\n\n"
            f"## Running the Application\n\n```bash\n{doc.running_instructions}\n```\n\n"
            f"## Testing Summary\n\n"
            f"- **Status:** {test_status}\n"
            f"- **Total Tests:** {context.test_report.total_tests}\n"
            f"- **Passed:** {context.test_report.passed_tests}\n"
            f"- **Failed:** {context.test_report.failed_tests}\n"
            f"- **Notes:** {doc.testing_summary}\n\n"
            f"## Known Limitations\n\n{limitations}\n"
        )
