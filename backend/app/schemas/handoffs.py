"""Strongly-typed Pydantic v2 agent handoff contracts defined in Section 2 & Section 3."""

from typing import ClassVar, Dict, List, Optional
from pydantic import BaseModel, Field


class FunctionalRequirementItem(BaseModel):
    """Single extracted functional requirement."""

    id: str = Field(..., description="Identifier such as FR-1")
    title: str
    description: str
    priority: str = Field(default="high")


class NonFunctionalRequirementItem(BaseModel):
    """Single extracted non-functional requirement."""

    id: str = Field(..., description="Identifier such as NFR-1")
    category: str
    description: str


class UserStoryItem(BaseModel):
    """Structured agile user story."""

    persona: str
    action: str
    benefit: str
    acceptance_criteria: List[str] = Field(default_factory=list)


class RequirementsSpecification(BaseModel):
    """Structured output contract emitted by the Requirements Analysis Agent."""

    project_name: str
    overview: str
    target_users: List[str]
    functional_requirements: List[FunctionalRequirementItem] = Field(..., min_length=1)
    non_functional_requirements: List[NonFunctionalRequirementItem] = Field(default_factory=list)
    user_stories: List[UserStoryItem] = Field(default_factory=list)
    domain_entities: List[str] = Field(default_factory=list)
    assumptions_and_defaults: List[str] = Field(default_factory=list)


class FileManifestItem(BaseModel):
    """Single planned file in the architectural blueprint."""

    relative_path: str
    description: str
    dependencies: List[str] = Field(default_factory=list)


class APIEndpointSpecification(BaseModel):
    """Planned API endpoint specification."""

    method: str
    path: str
    summary: str
    request_model: Optional[str] = None
    response_model: Optional[str] = None


class ArchitectureSpecification(BaseModel):
    """Structured output contract emitted by the Architecture Agent."""

    architecture_style: str
    language: str = "python"
    framework: str = "fastapi"
    database: str = "sqlite"
    test_runner: str = "pytest"
    file_manifest: List[FileManifestItem] = Field(..., min_length=1)
    data_models: List[Dict[str, str]] = Field(default_factory=list)
    api_endpoints: List[APIEndpointSpecification] = Field(default_factory=list)


class GeneratedFileItem(BaseModel):
    """Metadata of an actual file written inside the project workspace."""

    relative_path: str
    size_bytes: int = Field(..., ge=0)
    line_count: int = Field(..., ge=0)


class GeneratedProjectArtifacts(BaseModel):
    """Summary manifest emitted by the Coding Agent."""

    manifest: List[GeneratedFileItem] = Field(..., min_length=1)
    total_files: int = Field(..., ge=1)
    dependencies_file: str
    entry_point: str


class TestFailureItem(BaseModel):
    """Captured failure detail from actual subprocess test execution."""

    test_name: str
    file: str
    line_number: Optional[int] = None
    failure_type: str
    error_message: str
    traceback: str


class TestExecutionReport(BaseModel):
    """Real test execution telemetry emitted by the Testing Agent."""

    __test__: ClassVar[bool] = False
    success: bool
    exit_code: int
    total_tests: int = Field(..., ge=0)
    passed_tests: int = Field(..., ge=0)
    failed_tests: int = Field(..., ge=0)
    duration_seconds: float = Field(..., ge=0.0)
    failures: List[TestFailureItem] = Field(default_factory=list)
    raw_output: str


class PatchPlanItem(BaseModel):
    """Targeted file repair entry in a debugging plan."""

    file_path: str
    diagnosis: str
    proposed_fix: str


class DebuggingReport(BaseModel):
    """Diagnostic and patch summary emitted by the Debugging Agent."""

    iteration: int = Field(..., ge=1, le=3)
    failures_analyzed: int = Field(..., ge=0)
    root_cause_analysis: str
    patch_plan: List[PatchPlanItem] = Field(default_factory=list)
    modified_files: List[str] = Field(default_factory=list)
    status: str = Field(default="PATCH_APPLIED")


class ProjectDocumentation(BaseModel):
    """Structured documentation contract emitted by the Documentation Agent."""

    title: str
    description: str
    architecture_summary: str
    setup_and_installation: str
    running_instructions: str
    testing_summary: str
    known_limitations: List[str] = Field(default_factory=list)
