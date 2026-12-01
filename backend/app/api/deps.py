"""Shared FastAPI dependencies for configuration, event bus, workspace, and execution."""

from app.services.event_bus import WorkflowEventBus, default_event_bus
from app.services.execution_manager import WorkflowExecutionManager
from app.services.workspace_service import WorkspaceService

_default_workspace_service = WorkspaceService()
_default_execution_manager = WorkflowExecutionManager(
    workspace_service=_default_workspace_service,
    event_bus=default_event_bus,
)


def get_workspace_service() -> WorkspaceService:
    """Dependency providing WorkspaceService configured from active settings."""
    return _default_workspace_service


def get_event_bus() -> WorkflowEventBus:
    """Dependency providing the application WorkflowEventBus."""
    return default_event_bus


def get_execution_manager() -> WorkflowExecutionManager:
    """Dependency providing the singleton WorkflowExecutionManager."""
    return _default_execution_manager


def get_sse_heartbeat_seconds() -> float:
    """Heartbeat interval in seconds for idle SSE keepalive comments."""
    return 15.0
