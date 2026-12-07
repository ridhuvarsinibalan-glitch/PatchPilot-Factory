"""Domain enumerations aligned with Section 2 & Section 3 specifications."""

from enum import Enum


class WorkflowState(str, Enum):
    """11-state deterministic SDLC lifecycle states."""

    CREATED = "CREATED"
    REQUIREMENTS_ANALYSIS = "REQUIREMENTS_ANALYSIS"
    ARCHITECTURE_DESIGN = "ARCHITECTURE_DESIGN"
    CODE_GENERATION = "CODE_GENERATION"
    TESTING = "TESTING"
    DEBUGGING = "DEBUGGING"
    RETESTING = "RETESTING"
    DOCUMENTATION = "DOCUMENTATION"
    PAUSED_FOR_APPROVAL = "PAUSED_FOR_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class TaskStatus(str, Enum):
    """Execution status of an individual SDLC task."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    SKIPPED = "SKIPPED"


class AgentRole(str, Enum):
    """Canonical specialized agent roles."""

    ORCHESTRATOR = "ORCHESTRATOR"
    REQUIREMENTS = "REQUIREMENTS"
    ARCHITECTURE = "ARCHITECTURE"
    CODING = "CODING"
    TESTING = "TESTING"
    DEBUGGING = "DEBUGGING"
    DOCUMENTATION = "DOCUMENTATION"


class ArtifactType(str, Enum):
    """Structured Pydantic output types persisted as stage artifacts."""

    REQUIREMENTS = "RequirementsSpecification"
    ARCHITECTURE = "ArchitectureSpecification"
    GENERATED_ARTIFACTS = "GeneratedProjectArtifacts"
    TEST_REPORT = "TestExecutionReport"
    DEBUGGING_REPORT = "DebuggingReport"
    DOCUMENTATION = "ProjectDocumentation"


class EventLevel(str, Enum):
    """Severity levels for persisted workflow events."""

    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class ToolLogStatus(str, Enum):
    """Outcome classification for tool invocations."""

    ALLOWED = "ALLOWED"
    DENIED = "DENIED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ApprovalStatus(str, Enum):
    """Approval gate resolution status."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
