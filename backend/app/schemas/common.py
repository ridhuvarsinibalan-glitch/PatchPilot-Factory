"""Common API response schemas."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Service and database readiness check response."""

    status: str
    service: str
    version: str
    database: str
    workspaces_dir_ready: bool
    gemini_configured: bool


class ErrorResponse(BaseModel):
    """Standardized API error payload."""

    error: str
    detail: str
    errors: Optional[List[Dict[str, Any]]] = None
