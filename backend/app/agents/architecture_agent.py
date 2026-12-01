"""Architecture Agent: designs tech stack, components, data models, APIs, and file manifest."""

import json
from typing import Any, Dict, Tuple, Type

from app.agents.base import AgentInputValidationError, BaseAgent
from app.agents.context import ProjectContext
from app.schemas.enums import AgentRole, WorkflowState
from app.schemas.handoffs import ArchitectureSpecification

ARCHITECTURE_SYSTEM_PROMPT = """You are the Software Architecture Agent in PatchPilot Factory.
Consume the validated RequirementsSpecification and produce an ArchitectureSpecification JSON object.
- Select an appropriate lightweight technology stack matching the project requirements.
- Design clean, modular files in file_manifest (relative paths, descriptions, dependencies).
- Define data models and REST API endpoints where applicable.
- Always include a dependency file (e.g. requirements.txt) and automated test module(s).
Do NOT write implementation source code."""


class ArchitectureAgent(BaseAgent[ArchitectureSpecification]):
    """Translates validated requirements into a concrete technical ArchitectureSpecification."""

    @property
    def agent_id(self) -> str:
        return "architecture_agent"

    @property
    def agent_name(self) -> str:
        return "Architecture Design Agent"

    @property
    def role(self) -> AgentRole:
        return AgentRole.ARCHITECTURE

    @property
    def description(self) -> str:
        return "Designs modular application architecture, data models, APIs, and file manifest."

    @property
    def stage(self) -> str:
        return WorkflowState.ARCHITECTURE_DESIGN.value

    @property
    def output_schema(self) -> Type[ArchitectureSpecification]:
        return ArchitectureSpecification

    def validate_inputs(self, context: ProjectContext) -> Dict[str, Any]:
        meta = super().validate_inputs(context)
        if context.requirements is None:
            raise AgentInputValidationError(
                "ArchitectureAgent requires upstream RequirementsSpecification in ProjectContext."
            )
        meta["functional_requirements_count"] = len(context.requirements.functional_requirements)
        return meta

    def execute_core(
        self, context: ProjectContext
    ) -> Tuple[ArchitectureSpecification, int, Dict[str, Any]]:
        assert context.requirements is not None
        user_prompt = (
            f"Target Stack Preference: {context.target_stack}\n"
            f"Validated RequirementsSpecification:\n"
            f"{json.dumps(context.requirements.model_dump(), indent=2)}"
        )
        llm_res = self.llm_provider.generate_structured(
            system_prompt=ARCHITECTURE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=ArchitectureSpecification,
            temperature=0.2,
        )
        spec = ArchitectureSpecification.model_validate(llm_res.parsed_data)
        metadata = {
            "model": llm_res.model_name,
            "is_mock": llm_res.is_mock,
            "framework": spec.framework,
            "planned_files_count": len(spec.file_manifest),
        }
        return spec, llm_res.token_usage, metadata
