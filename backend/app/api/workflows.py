"""Workflow lifecycle API, background execution control, event history, and SSE streaming."""

import asyncio
import json
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import (
    get_event_bus,
    get_execution_manager,
    get_sse_heartbeat_seconds,
    get_workspace_service,
)
from app.database.repository import (
    EventRepository,
    ProjectRepository,
    TaskRepository,
    WorkflowRepository,
)
from app.database.session import get_db
from app.orchestrator.state_machine import TERMINAL_STATES
from app.schemas.enums import WorkflowState
from app.schemas.event import EventResponse, TestReportResponse
from app.schemas.task import AgentExecutionResponse
from app.schemas.workflow import (
    WorkflowCancelResponse,
    WorkflowCreate,
    WorkflowCreateRequest,
    WorkflowDetailResponse,
    WorkflowResponse,
    WorkflowStartResponse,
)
from app.services.event_bus import (
    TERMINAL_SSE_EVENTS,
    WorkflowEventBus,
    format_sse_frame,
    sanitize_value,
    to_sse_event_name,
)
from app.services.execution_manager import WorkflowExecutionManager
from app.services.workspace_service import WorkspaceService

router = APIRouter(tags=["Workflows"])


def _serialize_event(record) -> EventResponse:
    parsed_payload = json.loads(record.payload_json) if record.payload_json else None
    safe_payload = sanitize_value(parsed_payload) if parsed_payload is not None else None
    return EventResponse(
        id=record.id,
        event_uuid=record.event_uuid,
        project_id=record.project_id,
        workflow_id=record.workflow_id,
        event_type=record.event_type,
        level=record.level,
        source=record.source,
        message=sanitize_value(record.message),
        payload=safe_payload,
        created_at=record.created_at,
    )


def _record_to_bus_dict(record) -> dict:
    parsed_payload = json.loads(record.payload_json) if record.payload_json else None
    return {
        "id": record.id,
        "event_uuid": record.event_uuid,
        "project_id": record.project_id,
        "workflow_id": record.workflow_id,
        "event_type": record.event_type,
        "sse_event": to_sse_event_name(record.event_type),
        "level": record.level,
        "source": record.source,
        "message": record.message,
        "payload": parsed_payload,
        "created_at": record.created_at.isoformat(),
    }


def _parse_last_event_id(header_val: Optional[str], query_val: Optional[int]) -> int:
    if query_val is not None and query_val >= 0:
        return query_val
    if header_val is not None and header_val.strip():
        try:
            parsed = int(header_val.strip())
            return parsed if parsed >= 0 else 0
        except ValueError:
            return 0
    return 0


@router.post(
    "/api/workflows",
    response_model=WorkflowResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_workflow_from_request(
    payload: WorkflowCreateRequest,
    db: Session = Depends(get_db),
    workspace_service: WorkspaceService = Depends(get_workspace_service),
    event_bus: WorkflowEventBus = Depends(get_event_bus),
) -> WorkflowResponse:
    """
    Create a workflow from a new natural-language project description or for an existing project.
    Guarantees isolated workspace association and initial event persistence.
    """
    proj_repo = ProjectRepository(db)
    wf_repo = WorkflowRepository(db)
    evt_repo = EventRepository(db, event_bus=event_bus)

    if payload.project_id is not None:
        project = proj_repo.get(payload.project_id)
        workspace_service.initialize_workspace(project.id)
        project_id = project.id
    else:
        assert payload.prompt is not None and payload.name is not None
        project_id = str(uuid.uuid4())
        ws_path = workspace_service.initialize_workspace(project_id)
        proj_repo.create(
            project_id=project_id,
            name=payload.name,
            prompt=payload.prompt,
            target_stack=payload.target_stack,
            workspace_path=str(ws_path),
        )
        evt_repo.create_event(
            project_id=project_id,
            event_type="project_created",
            source="api",
            message=f"Project '{payload.name}' created with isolated workspace.",
            payload={"target_stack": payload.target_stack},
        )

    workflow = wf_repo.create(
        project_id=project_id,
        max_retries=payload.max_retries,
        require_approval=payload.require_approval,
    )
    evt_repo.create_event(
        project_id=project_id,
        workflow_id=workflow.id,
        event_type="workflow_created",
        source="api",
        message=f"Workflow initialized in state '{workflow.current_state}'.",
        payload={
            "max_retries": workflow.max_retries,
            "require_approval": workflow.require_approval,
        },
    )
    return WorkflowResponse.model_validate(workflow)


@router.post(
    "/api/projects/{project_id}/workflows",
    response_model=WorkflowResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_workflow(
    project_id: str,
    payload: WorkflowCreate | None = None,
    db: Session = Depends(get_db),
    workspace_service: WorkspaceService = Depends(get_workspace_service),
    event_bus: WorkflowEventBus = Depends(get_event_bus),
) -> WorkflowResponse:
    """Create a new workflow record bound strictly to an existing project."""
    ProjectRepository(db).get(project_id)
    workspace_service.initialize_workspace(project_id)
    max_retries = payload.max_retries if payload is not None else 3
    require_approval = payload.require_approval if payload is not None else False
    workflow = WorkflowRepository(db).create(
        project_id=project_id,
        max_retries=max_retries,
        require_approval=require_approval,
    )
    EventRepository(db, event_bus=event_bus).create_event(
        project_id=project_id,
        workflow_id=workflow.id,
        event_type="workflow_created",
        source="api",
        message=f"Workflow initialized in state '{workflow.current_state}'.",
        payload={"max_retries": workflow.max_retries},
    )
    return WorkflowResponse.model_validate(workflow)


@router.post(
    "/api/workflows/{workflow_id}/start",
    response_model=WorkflowStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_workflow(
    workflow_id: str,
    execution_manager: WorkflowExecutionManager = Depends(get_execution_manager),
) -> WorkflowStartResponse:
    """Schedule non-blocking background execution for an existing workflow."""
    result = await execution_manager.start_workflow(workflow_id)
    return WorkflowStartResponse(**result)


@router.post("/api/workflows/{workflow_id}/cancel", response_model=WorkflowCancelResponse)
async def cancel_workflow(
    workflow_id: str,
    execution_manager: WorkflowExecutionManager = Depends(get_execution_manager),
) -> WorkflowCancelResponse:
    """Request cooperative cancellation for an active or created workflow."""
    result = await execution_manager.cancel_workflow(workflow_id)
    return WorkflowCancelResponse(**result)


@router.get("/api/workflows", response_model=List[WorkflowResponse])
def list_workflows(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[WorkflowResponse]:
    """List workflows across projects ordered by newest first."""
    workflows = WorkflowRepository(db).list_all(skip=skip, limit=limit)
    return [WorkflowResponse.model_validate(w) for w in workflows]


@router.get("/api/projects/{project_id}/workflows", response_model=List[WorkflowResponse])
def list_project_workflows(
    project_id: str,
    db: Session = Depends(get_db),
) -> List[WorkflowResponse]:
    """List workflows belonging strictly to a specific project."""
    workflows = WorkflowRepository(db).list_by_project(project_id)
    return [WorkflowResponse.model_validate(w) for w in workflows]


@router.get("/api/workflows/{workflow_id}", response_model=WorkflowDetailResponse)
def get_workflow(workflow_id: str, db: Session = Depends(get_db)) -> WorkflowDetailResponse:
    """Get comprehensive workflow details including project context, agent executions, and tests."""
    wf_repo = WorkflowRepository(db)
    workflow = wf_repo.get(workflow_id)
    project = ProjectRepository(db).get(workflow.project_id)
    counts = wf_repo.get_counts(workflow_id)
    executions = TaskRepository(db).list_executions_by_project(
        project_id=workflow.project_id, workflow_id=workflow.id
    )
    reports = EventRepository(db).list_test_reports(
        project_id=workflow.project_id, workflow_id=workflow.id
    )
    recent_stages = [e.stage for e in executions]
    base = WorkflowResponse.model_validate(workflow)
    return WorkflowDetailResponse(
        **base.model_dump(),
        project_name=project.name,
        project_description=project.prompt,
        target_stack=project.target_stack,
        **counts,
        recent_stages=recent_stages,
        agent_executions=[AgentExecutionResponse.model_validate(e) for e in executions],
        test_reports=[TestReportResponse.model_validate(r) for r in reports],
    )


def _build_sse_response(
    workflow_id: str,
    initial_last_id: int,
    execution_manager: WorkflowExecutionManager,
    event_bus: WorkflowEventBus,
    heartbeat_seconds: float,
) -> StreamingResponse:
    async def event_stream():
        last_seen_id = initial_last_id
        queue = event_bus.subscribe(workflow_id)
        try:
            # 1. Replay missed persisted events in strict chronological order
            db = execution_manager.session_factory()
            try:
                wf = WorkflowRepository(db).get(workflow_id)
                missed = EventRepository(db, event_bus=event_bus).list_events_by_workflow(
                    workflow_id=workflow_id, after_id=last_seen_id, limit=500
                )
                is_terminal = WorkflowState(wf.current_state) in TERMINAL_STATES
            finally:
                db.close()

            for evt in missed:
                last_seen_id = evt.id
                yield format_sse_frame(_record_to_bus_dict(evt))

            if is_terminal:
                # Drain any queued events emitted concurrently during replay before closing
                while not queue.empty():
                    queued_evt = queue.get_nowait()
                    if queued_evt["id"] > last_seen_id:
                        last_seen_id = queued_evt["id"]
                        yield format_sse_frame(queued_evt)
                return

            # 2. Stream live events with periodic heartbeat comments and terminal completion check
            while True:
                try:
                    live_evt = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
                    if live_evt["id"] > last_seen_id:
                        last_seen_id = live_evt["id"]
                        yield format_sse_frame(live_evt)
                        if to_sse_event_name(live_evt["event_type"]) in TERMINAL_SSE_EVENTS:
                            while not queue.empty():
                                extra = queue.get_nowait()
                                if extra["id"] > last_seen_id:
                                    last_seen_id = extra["id"]
                                    yield format_sse_frame(extra)
                            break
                except asyncio.TimeoutError:
                    db = execution_manager.session_factory()
                    try:
                        wf = WorkflowRepository(db).get(workflow_id)
                        missed_tail = EventRepository(db, event_bus=event_bus).list_events_by_workflow(
                            workflow_id=workflow_id, after_id=last_seen_id, limit=100
                        )
                        terminal_now = WorkflowState(wf.current_state) in TERMINAL_STATES
                    finally:
                        db.close()

                    for tail_evt in missed_tail:
                        last_seen_id = tail_evt.id
                        yield format_sse_frame(_record_to_bus_dict(tail_evt))

                    if terminal_now:
                        break
                    yield ": heartbeat\n\n"
        except asyncio.CancelledError:
            # Safe client disconnect cleanup
            return
        finally:
            event_bus.unsubscribe(workflow_id, queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/api/workflows/{workflow_id}/events")
async def get_workflow_events(
    workflow_id: str,
    request: Request,
    after_id: Optional[int] = Query(default=None, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    last_event_id: Optional[str] = Header(default=None, alias="Last-Event-ID"),
    db: Session = Depends(get_db),
    execution_manager: WorkflowExecutionManager = Depends(get_execution_manager),
    event_bus: WorkflowEventBus = Depends(get_event_bus),
    heartbeat_seconds: float = Depends(get_sse_heartbeat_seconds),
):
    """
    Retrieve chronological persisted workflow events with cursor pagination (JSON),
    or stream live SSE events when client sends 'Accept: text/event-stream'.
    """
    WorkflowRepository(db).get(workflow_id)
    cursor = _parse_last_event_id(last_event_id, after_id)

    accept_header = request.headers.get("accept", "")
    if "text/event-stream" in accept_header.lower():
        return _build_sse_response(
            workflow_id=workflow_id,
            initial_last_id=cursor,
            execution_manager=execution_manager,
            event_bus=event_bus,
            heartbeat_seconds=heartbeat_seconds,
        )

    events = EventRepository(db, event_bus=event_bus).list_events_by_workflow(
        workflow_id=workflow_id, after_id=cursor, limit=limit
    )
    return [_serialize_event(e) for e in events]


@router.get("/api/workflows/{workflow_id}/events/stream")
@router.get("/api/workflows/{workflow_id}/stream")
async def stream_workflow_events(
    workflow_id: str,
    after_id: Optional[int] = Query(default=None, ge=0),
    last_event_id: Optional[str] = Header(default=None, alias="Last-Event-ID"),
    db: Session = Depends(get_db),
    execution_manager: WorkflowExecutionManager = Depends(get_execution_manager),
    event_bus: WorkflowEventBus = Depends(get_event_bus),
    heartbeat_seconds: float = Depends(get_sse_heartbeat_seconds),
) -> StreamingResponse:
    """Real-time Server-Sent Events (SSE) endpoint with replay and Last-Event-ID support."""
    WorkflowRepository(db).get(workflow_id)
    cursor = _parse_last_event_id(last_event_id, after_id)
    return _build_sse_response(
        workflow_id=workflow_id,
        initial_last_id=cursor,
        execution_manager=execution_manager,
        event_bus=event_bus,
        heartbeat_seconds=heartbeat_seconds,
    )
