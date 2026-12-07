"""Deterministic workflow state machine enforcing valid SDLC transitions."""

from typing import Dict, Set
from app.core.exceptions import PatchPilotError
from app.schemas.enums import WorkflowState


class InvalidStateTransitionError(PatchPilotError):
    """Raised when an invalid SDLC state transition is attempted."""

    def __init__(self, current_state: WorkflowState, target_state: WorkflowState):
        super().__init__(
            message=f"Invalid workflow state transition: {current_state.value} -> {target_state.value}.",
            status_code=409,
            error_code="INVALID_STATE_TRANSITION",
        )


TERMINAL_STATES: Set[WorkflowState] = {
    WorkflowState.COMPLETED,
    WorkflowState.FAILED,
    WorkflowState.CANCELLED,
}

ALLOWED_TRANSITIONS: Dict[WorkflowState, Set[WorkflowState]] = {
    WorkflowState.CREATED: {
        WorkflowState.REQUIREMENTS_ANALYSIS,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.REQUIREMENTS_ANALYSIS: {
        WorkflowState.ARCHITECTURE_DESIGN,
        WorkflowState.PAUSED_FOR_APPROVAL,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.ARCHITECTURE_DESIGN: {
        WorkflowState.CODE_GENERATION,
        WorkflowState.PAUSED_FOR_APPROVAL,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.CODE_GENERATION: {
        WorkflowState.TESTING,
        WorkflowState.PAUSED_FOR_APPROVAL,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.TESTING: {
        WorkflowState.DOCUMENTATION,
        WorkflowState.DEBUGGING,
        WorkflowState.PAUSED_FOR_APPROVAL,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.DEBUGGING: {
        WorkflowState.RETESTING,
        WorkflowState.PAUSED_FOR_APPROVAL,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.RETESTING: {
        WorkflowState.DOCUMENTATION,
        WorkflowState.DEBUGGING,
        WorkflowState.PAUSED_FOR_APPROVAL,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.DOCUMENTATION: {
        WorkflowState.COMPLETED,
        WorkflowState.PAUSED_FOR_APPROVAL,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.PAUSED_FOR_APPROVAL: {
        WorkflowState.REQUIREMENTS_ANALYSIS,
        WorkflowState.ARCHITECTURE_DESIGN,
        WorkflowState.CODE_GENERATION,
        WorkflowState.TESTING,
        WorkflowState.DEBUGGING,
        WorkflowState.RETESTING,
        WorkflowState.DOCUMENTATION,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.COMPLETED: set(),
    WorkflowState.FAILED: set(),
    WorkflowState.CANCELLED: set(),
}


def validate_transition(current_state: WorkflowState, target_state: WorkflowState) -> None:
    """Validate that transitioning from current_state to target_state is permitted."""
    if current_state == target_state:
        return
    allowed = ALLOWED_TRANSITIONS.get(current_state, set())
    if target_state not in allowed:
        raise InvalidStateTransitionError(current_state, target_state)
