"""Centralized application configuration loaded from environment variables."""

import os
from pathlib import Path
from typing import List
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Resolve paths relative to patchpilot-factory/
_CORE_DIR = Path(__file__).resolve().parent
_APP_DIR = _CORE_DIR.parent
_BACKEND_DIR = _APP_DIR.parent
_PROJECT_ROOT = _BACKEND_DIR.parent

# Load .env from project root or backend directory if present
load_dotenv(_PROJECT_ROOT / ".env")
load_dotenv(_BACKEND_DIR / ".env")


def _parse_cors_origins(raw: str) -> List[str]:
    if not raw.strip():
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


MAX_DEBUG_RETRY_LIMIT = 3


def _clamp_debug_retries(raw_value: int) -> int:
    return max(0, min(int(raw_value), MAX_DEBUG_RETRY_LIMIT))


class Settings(BaseModel):
    """Centralized strongly-typed settings for PatchPilot Factory."""

    app_name: str = "PatchPilot Factory API"
    app_version: str = "0.4.0"

    # Server configuration
    host: str = Field(default_factory=lambda: os.getenv("HOST", "127.0.0.1"))
    port: int = Field(default_factory=lambda: int(os.getenv("PORT", "8000")))
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    cors_origins: List[str] = Field(
        default_factory=lambda: _parse_cors_origins(
            os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        )
    )

    # Paths
    project_root: Path = _PROJECT_ROOT
    backend_dir: Path = _BACKEND_DIR
    data_dir: Path = Field(
        default_factory=lambda: Path(
            os.getenv("DATA_DIR", str(_PROJECT_ROOT / "data"))
        ).resolve()
    )
    workspaces_dir: Path = Field(
        default_factory=lambda: Path(
            os.getenv("WORKSPACES_DIR", str(_PROJECT_ROOT / "workspaces"))
        ).resolve()
    )

    # Database configuration
    database_url: str = Field(
        default_factory=lambda: (
            os.getenv("DATABASE_URL")
            or f"sqlite:///{(_PROJECT_ROOT / 'data' / 'patchpilot_factory.db').as_posix()}"
        )
    )

    # Gemini API configuration (not exposed to frontend)
    gemini_api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = Field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    )
    gemini_fallback_model: str = Field(
        default_factory=lambda: os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.0-flash")
    )
    gemini_timeout_seconds: float = Field(
        default_factory=lambda: float(os.getenv("GEMINI_TIMEOUT_SECONDS", "60.0"))
    )
    gemini_max_output_tokens: int = Field(
        default_factory=lambda: int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))
    )
    gemini_max_retries: int = Field(
        default_factory=lambda: int(os.getenv("GEMINI_MAX_RETRIES", "3"))
    )

    # Orchestration & execution limits
    max_debug_retries: int = Field(
        default_factory=lambda: _clamp_debug_retries(int(os.getenv("MAX_DEBUG_RETRIES", "3")))
    )
    command_timeout_seconds: int = Field(
        default_factory=lambda: int(os.getenv("COMMAND_TIMEOUT_SECONDS", "30"))
    )
    max_output_chars: int = Field(
        default_factory=lambda: int(os.getenv("MAX_OUTPUT_CHARS", "50000"))
    )

    def ensure_directories(self) -> None:
        """Ensure required runtime directories exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.workspaces_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
