"""Domain exceptions and FastAPI exception handlers."""

import logging
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

logger = logging.getLogger(__name__)


class PatchPilotError(Exception):
    """Base exception for PatchPilot Factory domain errors."""

    def __init__(self, message: str, status_code: int = 400, error_code: str = "DOMAIN_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


class ResourceNotFoundError(PatchPilotError):
    """Raised when a requested project, workflow, task, or artifact does not exist."""

    def __init__(self, resource_type: str, resource_id: str):
        super().__init__(
            message=f"{resource_type} '{resource_id}' not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
        )


class ConflictError(PatchPilotError):
    """Raised on duplicate or conflicting state operations."""

    def __init__(self, message: str):
        super().__init__(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            error_code="CONFLICT",
        )


class WorkspaceSecurityError(PatchPilotError):
    """Raised when an operation attempts to escape a project's isolated workspace."""

    def __init__(self, message: str):
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="WORKSPACE_SECURITY_ERROR",
        )


class DatabaseOperationError(PatchPilotError):
    """Raised on unexpected database persistence errors."""

    def __init__(self, message: str = "Database operation failed."):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="DATABASE_ERROR",
        )


def register_exception_handlers(app: FastAPI) -> None:
    """Register global JSON exception handlers on the FastAPI instance."""

    @app.exception_handler(PatchPilotError)
    async def handle_domain_error(_: Request, exc: PatchPilotError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.error_code,
                "detail": exc.message,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "validation_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": "VALIDATION_ERROR",
                "detail": "Request validation failed.",
                "errors": errors,
            },
        )

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("SQLAlchemy integrity error: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "error": "INTEGRITY_ERROR",
                "detail": "Database constraint or foreign-key integrity violation.",
            },
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(_: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("Unexpected database error: %s", exc, exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "DATABASE_ERROR",
                "detail": "An internal database error occurred.",
            },
        )
