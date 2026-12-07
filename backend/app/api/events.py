"""Project-scoped event, tool log, and test report endpoints."""

import json
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.repository import EventRepository
from app.database.session import get_db
from app.schemas.event import (
    EventCreate,
    EventResponse,
    TestReportResponse,
    ToolLogResponse,
)
from app.services.event_bus import sanitize_value

router = APIRouter(prefix="/api/projects/{project_id}", tags=["Events & Logs"])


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


@router.post("/events", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(
    project_id: str,
    payload: EventCreate,
    db: Session = Depends(get_db),
) -> EventResponse:
    """Persist an ordered audit event for a project."""
    record = EventRepository(db).create_event(
        project_id=project_id,
        workflow_id=payload.workflow_id,
        event_type=payload.event_type,
        level=payload.level.value,
        source=payload.source,
        message=payload.message,
        payload=payload.payload,
    )
    return _serialize_event(record)


@router.get("/events", response_model=List[EventResponse])
def list_events(
    project_id: str,
    workflow_id: Optional[str] = Query(default=None),
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
) -> List[EventResponse]:
    """List ordered audit events strictly scoped to a project."""
    events = EventRepository(db).list_events_by_project(
        project_id=project_id,
        workflow_id=workflow_id,
        after_id=after_id,
        limit=limit,
    )
    return [_serialize_event(e) for e in events]


@router.get("/tool-logs", response_model=List[ToolLogResponse])
def list_tool_logs(
    project_id: str,
    db: Session = Depends(get_db),
) -> List[ToolLogResponse]:
    """List tool execution logs strictly scoped to a project."""
    logs = EventRepository(db).list_tool_logs_by_project(project_id=project_id)
    return [ToolLogResponse.model_validate(item) for item in logs]


@router.get("/test-reports", response_model=List[TestReportResponse])
def list_test_reports(
    project_id: str,
    workflow_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[TestReportResponse]:
    """List test execution reports strictly scoped to a project."""
    reports = EventRepository(db).list_test_reports(
        project_id=project_id, workflow_id=workflow_id
    )
    return [TestReportResponse.model_validate(r) for r in reports]
