"""Pytest fixtures providing isolated temporary SQLite databases and TestClient."""

from pathlib import Path
from typing import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_workspace_service
from app.database.session import create_db_engine, get_db, init_db
from app.main import create_app
from app.services.workspace_service import WorkspaceService


@pytest.fixture()
def temp_env(tmp_path: Path):
    """Create isolated SQLite database engine and workspaces directory per test."""
    db_file = tmp_path / "test_factory.db"
    workspaces_dir = tmp_path / "workspaces"
    workspaces_dir.mkdir(parents=True, exist_ok=True)

    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    yield {
        "db_file": db_file,
        "workspaces_dir": workspaces_dir,
        "engine": engine,
        "SessionLocal": TestingSessionLocal,
    }

    engine.dispose()


@pytest.fixture()
def db_session(temp_env) -> Generator[Session, None, None]:
    """Provide a clean SQLAlchemy session backed by the temporary SQLite DB."""
    session = temp_env["SessionLocal"]()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def workspace_service(temp_env) -> WorkspaceService:
    """Provide an isolated WorkspaceService rooted inside tmp_path."""
    return WorkspaceService(workspaces_root=temp_env["workspaces_dir"])


@pytest.fixture()
def client(temp_env, workspace_service: WorkspaceService) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to isolated DB and workspace dependencies."""
    app = create_app(initialize_runtime=False)
    TestingSessionLocal = temp_env["SessionLocal"]

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_workspace_service] = lambda: workspace_service

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
