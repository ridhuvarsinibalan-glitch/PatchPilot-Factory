"""Human approval gate inspection and approve/reject endpoints."""

from typing import List, Optional
from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_event_bus, get_execution_manager
from app.database.repository import EventRepository
from app.database.session import get_db
from app.schemas.enums import EventLevel, ToolLogStatus
from app.schemas.event import ApprovalDecisionRequest, ApprovalResponse
from app.services.event_bus import WorkflowEventBus
from app.services.execution_manager import WorkflowExecutionManager

router = APIRouter(tags=["Approvals"])


@router.get("/api/workflows/{workflow_id}/approvals", response_model=List[ApprovalResponse])
def list_workflow_approvals(
    workflow_id: str,
    db: Session = Depends(get_db),
    event_bus: WorkflowEventBus = Depends(get_event_bus),
) -> List[ApprovalResponse]:
    """List approval gate records associated with a workflow."""
    records = EventRepository(db, event_bus=event_bus).list_approvals_by_workflow(workflow_id)
    return [ApprovalResponse.model_validate(item) for item in records]


@router.post("/api/approvals/{approval_id}/approve", response_model=ApprovalResponse)
async def approve_operation(
    approval_id: str,
    payload: Optional[ApprovalDecisionRequest] = Body(default=None),
    db: Session = Depends(get_db),
    event_bus: WorkflowEventBus = Depends(get_event_bus),
    execution_manager: WorkflowExecutionManager = Depends(get_execution_manager),
) -> ApprovalResponse:
    """
    Validate pending status, expiration, and SHA-256 payload checksum,
    mark approval APPROVED, log audit trail, and resume paused workflow execution.
    """
    evt_repo = EventRepository(db, event_bus=event_bus)
    record = evt_repo.resolve_approval(
        approval_id=approval_id,
        approved=True,
        decision_note=payload.decision_note if payload else None,
        expected_workflow_id=payload.workflow_id if payload else None,
        expected_payload_hash=payload.expected_payload_hash if payload else None,
    )

    evt_repo.create_tool_log(
        project_id=record.project_id,
        workflow_id=record.workflow_id,
        agent_name=record.requested_by,
        tool_name=record.action_type,
        arguments={"approval_id": record.id, "stage": record.stage, "decision": "APPROVED"},
        status=ToolLogStatus.ALLOWED.value,
        result_summary=f"Approved by human reviewer: {record.decision_note or 'no note'}",
    )
    evt_repo.create_event(
        project_id=record.project_id,
        workflow_id=record.workflow_id,
        event_type="approval_resolved",
        level=EventLevel.INFO.value,
        source="approval_gate",
        message=f"Approval '{record.id}' granted for stage '{record.stage}' ({record.action_type}).",
        payload={
            "approval_id": record.id,
            "stage": record.stage,
            "status": record.status,
            "decision_note": record.decision_note,
        },
    )

    await execution_manager.resume_workflow_after_approval(record.workflow_id)
    return ApprovalResponse.model_validate(record)


@router.post("/api/approvals/{approval_id}/reject", response_model=ApprovalResponse)
def reject_operation(
    approval_id: str,
    payload: Optional[ApprovalDecisionRequest] = Body(default=None),
    db: Session = Depends(get_db),
    event_bus: WorkflowEventBus = Depends(get_event_bus),
    execution_manager: WorkflowExecutionManager = Depends(get_execution_manager),
) -> ApprovalResponse:
    """
    Validate pending status, expiration, and SHA-256 payload checksum,
    mark approval REJECTED, log audit denial, and cancel the paused workflow without executing the operation.
    """
    evt_repo = EventRepository(db, event_bus=event_bus)
    record = evt_repo.resolve_approval(
        approval_id=approval_id,
        approved=False,
        decision_note=payload.decision_note if payload else None,
        expected_workflow_id=payload.workflow_id if payload else None,
        expected_payload_hash=payload.expected_payload_hash if payload else None,
    )

    reason = (
        f"Approval '{record.id}' rejected for stage '{record.stage}': "
        f"{record.decision_note or 'Rejected by human reviewer.'}"
    )
    evt_repo.create_tool_log(
        project_id=record.project_id,
        workflow_id=record.workflow_id,
        agent_name=record.requested_by,
        tool_name=record.action_type,
        arguments={"approval_id": record.id, "stage": record.stage, "decision": "REJECTED"},
        status=ToolLogStatus.DENIED.value,
        error_message=reason,
    )
    evt_repo.create_event(
        project_id=record.project_id,
        workflow_id=record.workflow_id,
        event_type="approval_resolved",
        level=EventLevel.WARNING.value,
        source="approval_gate",
        message=reason,
        payload={
            "approval_id": record.id,
            "stage": record.stage,
            "status": record.status,
            "decision_note": record.decision_note,
        },
    )

    execution_manager.abort_rejected_workflow(record.workflow_id, reason=reason)
    return ApprovalResponse.model_validate(record)
