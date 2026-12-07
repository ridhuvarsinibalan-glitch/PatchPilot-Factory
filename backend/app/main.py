"""PatchPilot Factory FastAPI Application Entrypoint (Section 4 Foundation)."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.approvals import router as approvals_router
from app.api.artifacts import router as artifacts_router
from app.api.deps import get_execution_manager
from app.api.events import router as events_router
from app.api.health import router as health_router
from app.api.projects import router as projects_router
from app.api.tasks import router as tasks_router
from app.api.workflows import router as workflows_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.database.session import init_db


def create_app(initialize_runtime: bool = True) -> FastAPI:
    """Create and configure the PatchPilot Factory FastAPI application."""

    @asynccontextmanager
    async def _app_lifespan(_: FastAPI):
        """Initialize logging, required runtime directories, and SQLite schema on startup."""
        setup_logging(settings.log_level)
        if initialize_runtime:
            settings.ensure_directories()
            init_db()
            get_execution_manager().reconcile_stale_workflows()
        yield
        await get_execution_manager().shutdown(timeout=5.0)

    application = FastAPI(
        title=settings.app_name,
        description="Backend Foundation for PatchPilot Factory: Multi-Agent SDLC Software Factory",
        version=settings.app_version,
        lifespan=_app_lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

    application.include_router(health_router)
    application.include_router(projects_router)
    application.include_router(workflows_router)
    application.include_router(approvals_router)
    application.include_router(tasks_router)
    application.include_router(artifacts_router)
    application.include_router(events_router)

    @application.get("/", tags=["Root"])
    def root():
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "status": "running",
            "docs": "/docs",
            "health": "/health",
        }

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)
