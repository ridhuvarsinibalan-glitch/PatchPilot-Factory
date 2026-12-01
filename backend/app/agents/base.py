"""BaseAgent abstraction providing lifecycle, validation, timing, logging, and DI."""

from abc import ABC, abstractmethod
import logging
import time
from typing import Any, Dict, Generic, Optional, Type, TypeVar
from pydantic import BaseModel, Field, ValidationError

from app.agents.context import ProjectContext
from app.core.exceptions import PatchPilotError
from app.llm.base import BaseLLMProvider, LLMProviderError
from app.schemas.enums import AgentRole, TaskStatus
from app.services.execution_service import ExecutionInterface

OutputT = TypeVar("OutputT", bound=BaseModel)


class AgentInputValidationError(ValueError):
    """Raised when required upstream context/inputs for an agent are missing or invalid."""


class AgentOutputValidationError(ValueError):
    """Raised when an agent's output fails Pydantic schema validation."""


class AgentExecutionResult(BaseModel):
    """Structured execution result emitted by every specialized agent."""

    agent_id: str
    agent_name: str
    agent_role: AgentRole
    stage: str
    status: TaskStatus
    project_id: str
    workflow_id: str
    output: Optional[BaseModel] = None
    input_metadata: Dict[str, Any] = Field(default_factory=dict)
    output_metadata: Dict[str, Any] = Field(default_factory=dict)
    duration_seconds: float = Field(..., ge=0.0)
    token_usage: int = Field(default=0, ge=0)
    is_mock: bool = False
    error_message: Optional[str] = None


class BaseAgent(ABC, Generic[OutputT]):
    """
    Reusable abstract base agent enforcing consistent identity, lifecycle,
    dependency injection, input/output Pydantic validation, timing, and error handling.
    """

    def __init__(
        self,
        llm_provider: BaseLLMProvider,
        execution_service: Optional[ExecutionInterface] = None,
    ):
        self.llm_provider = llm_provider
        self.execution_service = execution_service
        self.logger = logging.getLogger(f"agent.{self.role.value.lower()}")

    @property
    @abstractmethod
    def agent_id(self) -> str:
        """Stable identifier for this agent type."""

    @property
    @abstractmethod
    def agent_name(self) -> str:
        """Human-readable agent name."""

    @property
    @abstractmethod
    def role(self) -> AgentRole:
        """RBAC role enum value."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Concise description of agent responsibilities."""

    @property
    @abstractmethod
    def stage(self) -> str:
        """Primary SDLC stage name."""

    @property
    @abstractmethod
    def output_schema(self) -> Type[OutputT]:
        """Expected Pydantic v2 output contract class."""

    def validate_inputs(self, context: ProjectContext) -> Dict[str, Any]:
        """Validate required context/upstream dependencies before execution. Returns input metadata."""
        if not context.project_id or not context.workflow_id:
            raise AgentInputValidationError("ProjectContext must carry valid project_id and workflow_id.")
        if not context.user_prompt or len(context.user_prompt.strip()) < 10:
            raise AgentInputValidationError("ProjectContext.user_prompt must be at least 10 characters.")
        return {
            "project_id": context.project_id,
            "workflow_id": context.workflow_id,
            "stage": self.stage,
            "retry_count": context.retry_count,
        }

    @abstractmethod
    def execute_core(self, context: ProjectContext) -> tuple[OutputT, int, Dict[str, Any]]:
        """
        Execute agent-specific domain work.
        Returns tuple: (validated_output_model, token_usage, output_metadata).
        """

    def validate_output(self, raw_output: Any) -> OutputT:
        """Ensure returned output conforms strictly to self.output_schema."""
        if isinstance(raw_output, self.output_schema):
            return raw_output
        try:
            if isinstance(raw_output, BaseModel):
                return self.output_schema.model_validate(raw_output.model_dump())
            return self.output_schema.model_validate(raw_output)
        except ValidationError as exc:
            raise AgentOutputValidationError(
                f"{self.agent_name} produced invalid {self.output_schema.__name__}: {exc}"
            ) from exc

    def run(self, context: ProjectContext) -> AgentExecutionResult:
        """
        Full managed agent lifecycle:
        validate_inputs -> execute_core -> validate_output -> structured AgentExecutionResult.
        Never fabricates success on error.
        """
        start = time.perf_counter()
        input_meta: Dict[str, Any] = {}
        try:
            input_meta = self.validate_inputs(context)
            self.logger.info(
                "Starting %s for project=%s workflow=%s",
                self.agent_name,
                context.project_id,
                context.workflow_id,
            )
            raw_output, token_usage, output_meta = self.execute_core(context)
            validated_output = self.validate_output(raw_output)
            duration = round(time.perf_counter() - start, 4)
            self.logger.info(
                "Completed %s in %.3fs (mock=%s)",
                self.agent_name,
                duration,
                self.llm_provider.is_mock,
            )
            return AgentExecutionResult(
                agent_id=self.agent_id,
                agent_name=self.agent_name,
                agent_role=self.role,
                stage=self.stage,
                status=TaskStatus.COMPLETED,
                project_id=context.project_id,
                workflow_id=context.workflow_id,
                output=validated_output,
                input_metadata=input_meta,
                output_metadata=output_meta,
                duration_seconds=duration,
                token_usage=token_usage,
                is_mock=self.llm_provider.is_mock,
                error_message=None,
            )
        except (AgentInputValidationError, AgentOutputValidationError, LLMProviderError, PatchPilotError, Exception) as exc:
            duration = round(time.perf_counter() - start, 4)
            self.logger.warning(
                "Agent %s failed after %.3fs: %s",
                self.agent_name,
                duration,
                exc,
            )
            return AgentExecutionResult(
                agent_id=self.agent_id,
                agent_name=self.agent_name,
                agent_role=self.role,
                stage=self.stage,
                status=TaskStatus.FAILED,
                project_id=context.project_id,
                workflow_id=context.workflow_id,
                output=None,
                input_metadata=input_meta,
                output_metadata={},
                duration_seconds=duration,
                token_usage=0,
                is_mock=self.llm_provider.is_mock,
                error_message=str(exc),
            )
