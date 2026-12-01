"""Requirements Analysis Agent: converts natural-language prompt into RequirementsSpecification."""

import json
from typing import Any, Dict, Tuple, Type

from app.agents.base import BaseAgent
from app.agents.context import ProjectContext
from app.schemas.enums import AgentRole, WorkflowState
from app.schemas.handoffs import RequirementsSpecification

REQUIREMENTS_SYSTEM_PROMPT = """You are the Requirements Analysis Agent in PatchPilot Factory.
Analyze the user's natural-language software request and produce a structured, unambiguous
RequirementsSpecification JSON object.
- Extract clear functional requirements with priorities.
- Extract measurable non-functional requirements.
- Formulate user stories with verifiable acceptance criteria.
- Identify domain entities and document sensible defaults for any omitted details.
Do NOT design system code or file structures."""


class RequirementsAgent(BaseAgent[RequirementsSpecification]):
    """Analyzes natural-language ideas into structured software requirements."""

    @property
    def agent_id(self) -> str:
        return "requirements_agent"

    @property
    def agent_name(self) -> str:
        return "Requirements Analysis Agent"

    @property
    def role(self) -> AgentRole:
        return AgentRole.REQUIREMENTS

    @property
    def description(self) -> str:
        return "Analyzes natural-language requests into structured RequirementsSpecification artifacts."

    @property
    def stage(self) -> str:
        return WorkflowState.REQUIREMENTS_ANALYSIS.value

    @property
    def output_schema(self) -> Type[RequirementsSpecification]:
        return RequirementsSpecification

    def execute_core(
        self, context: ProjectContext
    ) -> Tuple[RequirementsSpecification, int, Dict[str, Any]]:
        user_prompt = (
            f"Project Name: {context.project_name}\n"
            f"Preferred Target Stack: {context.target_stack}\n"
            f"User Application Request:\n{context.user_prompt}"
        )
        llm_res = self.llm_provider.generate_structured(
            system_prompt=REQUIREMENTS_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=RequirementsSpecification,
            temperature=0.2,
        )
        spec = RequirementsSpecification.model_validate(llm_res.parsed_data)
        metadata = {
            "model": llm_res.model_name,
            "is_mock": llm_res.is_mock,
            "functional_requirements_count": len(spec.functional_requirements),
            "user_stories_count": len(spec.user_stories),
        }
        return spec, llm_res.token_usage, metadata
