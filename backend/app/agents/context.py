"""Shared project context model passed between Orchestrator and specialized agents."""

from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import MAX_DEBUG_RETRY_LIMIT
from app.schemas.enums import WorkflowState
from app.schemas.handoffs import (
    ArchitectureSpecification,
    DebuggingReport,
    GeneratedProjectArtifacts,
    ProjectDocumentation,
    RequirementsSpecification,
    TestExecutionReport,
)


class ProjectContext(BaseModel):
    """Unified shared project context owned and updated exclusively by the Orchestrator."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    project_id: str
    workflow_id: str
    project_name: str
    user_prompt: str
    target_stack: str = "fastapi_sqlite"
    workspace_path: Path
    current_state: WorkflowState = WorkflowState.CREATED
    retry_count: int = Field(default=0, ge=0)
    max_retries: int = Field(default=MAX_DEBUG_RETRY_LIMIT, ge=0, le=MAX_DEBUG_RETRY_LIMIT)
    is_retest: bool = False

    # Validated upstream SDLC artifacts
    requirements: Optional[RequirementsSpecification] = None
    architecture: Optional[ArchitectureSpecification] = None
    generated_artifacts: Optional[GeneratedProjectArtifacts] = None
    test_report: Optional[TestExecutionReport] = None
    test_history: List[TestExecutionReport] = Field(default_factory=list)
    debugging_history: List[DebuggingReport] = Field(default_factory=list)
    documentation: Optional[ProjectDocumentation] = None
