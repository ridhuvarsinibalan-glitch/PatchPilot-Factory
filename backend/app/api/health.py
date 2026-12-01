"""Health check endpoints verifying API and SQLite database readiness."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_workspace_service
from app.core.config import settings
from app.database.session import get_db
from app.schemas.common import HealthResponse
from app.services.workspace_service import WorkspaceService

router = APIRouter(tags=["Health"])


def _check_health(db: Session, workspace_service: WorkspaceService) -> HealthResponse:
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        database=db_status,
        workspaces_dir_ready=workspace_service.workspaces_root.exists(),
        gemini_configured=bool(settings.gemini_api_key.strip()),
    )


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    workspace_service: WorkspaceService = Depends(get_workspace_service),
) -> HealthResponse:
    """Primary health check endpoint."""
    return _check_health(db, workspace_service)


@router.get("/api/health", response_model=HealthResponse)
def api_health_check(
    db: Session = Depends(get_db),
    workspace_service: WorkspaceService = Depends(get_workspace_service),
) -> HealthResponse:
    """API-prefixed health check endpoint."""
    return _check_health(db, workspace_service)
