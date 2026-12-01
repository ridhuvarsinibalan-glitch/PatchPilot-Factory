"""Project-scoped task and agent execution telemetry endpoints."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.repository import TaskRepository
from app.database.session import get_db
from app.schemas.task import (
    AgentExecutionResponse,
    TaskCreate,
    TaskResponse,
    TaskUpdate,
)

router = APIRouter(prefix="/api/projects/{project_id}", tags=["Tasks"])


@router.post(
    "/workflows/{workflow_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    project_id: str,
    workflow_id: str,
    payload: TaskCreate,
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Create a task strictly scoped to the specified project and workflow."""
    task = TaskRepository(db).create_task(
        project_id=project_id,
        workflow_id=workflow_id,
        title=payload.title,
        description=payload.description,
        assigned_agent=payload.assigned_agent.value,
        stage=payload.stage,
        order_index=payload.order_index,
        retry_attempt=payload.retry_attempt,
    )
    return TaskResponse.model_validate(task)


@router.get("/tasks", response_model=List[TaskResponse])
def list_project_tasks(
    project_id: str,
    workflow_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[TaskResponse]:
    """List all tasks belonging strictly to the specified project."""
    tasks = TaskRepository(db).list_by_project(project_id=project_id, workflow_id=workflow_id)
    return [TaskResponse.model_validate(t) for t in tasks]


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task(
    project_id: str,
    task_id: str,
    payload: TaskUpdate,
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Update task status scoped to project ownership."""
    task = TaskRepository(db).update_task_status(
        project_id=project_id,
        task_id=task_id,
        status=payload.status,
        error_message=payload.error_message,
    )
    return TaskResponse.model_validate(task)


@router.get("/executions", response_model=List[AgentExecutionResponse])
def list_project_executions(
    project_id: str,
    workflow_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[AgentExecutionResponse]:
    """List agent execution history records belonging strictly to the specified project."""
    executions = TaskRepository(db).list_executions_by_project(
        project_id=project_id, workflow_id=workflow_id
    )
    return [AgentExecutionResponse.model_validate(e) for e in executions]
